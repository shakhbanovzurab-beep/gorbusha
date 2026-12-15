"""The administrator's Leo works the complaint queue (ADR 0098 LO-D6).

`moderation.complaints` lists complaints by status, target and words; `moderation.complaint`
reads one — the reporter's description, the history and the reported account's earlier
complaints — with the reporter's words labelled as text another party wrote. Two of the admin
panel's decisions wait for the operator's approval on a card: `admin.settle_complaint` moves the
status and tells the reporter, which cannot be taken back; `admin.sanction` restricts, blocks or
returns the reported account and tells it why.
"""

from datetime import datetime, timedelta
from http import HTTPStatus
from typing import Final, Literal
from uuid import UUID

from pydantic import BaseModel, Field, JsonValue

from gorbusha.core.agent_tools.bindings import AgentTool, ReadTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.operator import operator_only, operator_wording
from gorbusha.core.agent_tools.provenance import Provenance
from gorbusha.core.agent_tools.results import ToolErrorCode, ToolResult
from gorbusha.core.agent_tools.spec import Reversibility, ToolEffect, ToolSpec
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.idempotency.action_items import ActionItems
from gorbusha.core.idempotency.operator_writes import OperatorWrite, Planned
from gorbusha.core.kernel.errors import AppError
from gorbusha.features.complaints.application.admin import AdminComplaints
from gorbusha.features.complaints.application.facts import (
    AdminQuery,
    ComplaintFacts,
    Sanction,
    StatusChange,
)
from gorbusha.features.complaints.domain.complaints import Status

TOOLSET: Final = "moderation"
type SanctionKind = Literal["restrict", "block", "unblock"]
SANCTIONS: Final[dict[str, SanctionKind]] = {
    "restrict": "restrict", "block": "block", "unblock": "unblock",
}  # fmt: skip


class ComplaintsIn(BaseModel):
    model_config = {"extra": "forbid"}

    status: Status | Literal["all"] = Field(default=Status.NEW, description="Which status, or all.")
    query: str = Field(default="", max_length=120, description="Words of a reporter or target.")
    limit: int = Field(default=30, ge=1, le=100, description="How many complaints, newest first.")


class ComplaintOut(BaseModel):
    id: UUID = Field(description="The complaint.")
    reference: str = Field(description="Its reference.")
    reporter: str = Field(description="Who complained.")
    target_type: str = Field(description="What was reported.")
    target_id: UUID = Field(description="The reported account or object.")
    target: str = Field(description="Its name.")
    reason: str = Field(description="The reason chosen.")
    status: str = Field(description="Its status.")
    created_at: datetime = Field(description="When it was filed.")


class ComplaintsOut(BaseModel):
    complaints: list[ComplaintOut] = Field(description="Newest first.")
    counts: dict[str, int] = Field(description="Complaints per status.")


class ComplaintIn(BaseModel):
    model_config = {"extra": "forbid"}

    complaint_id: UUID = Field(description="The complaint, as moderation.complaints lists it.")


class StepOut(BaseModel):
    at: datetime = Field(description="When.")
    kind: str = Field(description="status, comment, warning, block …")
    text: str = Field(description="What was written.")
    internal: bool = Field(description="Kept from the reporter.")


class ComplaintReadOut(BaseModel):
    complaint: ComplaintOut = Field(description="The complaint.")
    description: str = Field(description="The reporter's words.")
    resolution: str = Field(description="The resolution so far.")
    history: list[StepOut] = Field(description="Its processing, oldest first.")
    target_status: str | None = Field(description="The reported account's status.")
    target_earlier: list[str] = Field(description="Earlier complaints about the same target.")


class SettleIn(BaseModel):
    model_config = {"extra": "forbid"}

    complaint_id: UUID = Field(description="The complaint.")
    status: Status = Field(description="reviewing, confirmed, rejected or closed.")
    resolution: str = Field(default="", max_length=5_000, description="What the reporter reads.")


class SanctionIn(BaseModel):
    model_config = {"extra": "forbid"}

    complaint_id: UUID = Field(description="The complaint whose reported account is acted on.")
    kind: SanctionKind = Field(
        description="restrict pauses trading, block freezes the account, unblock returns it."
    )
    reason: str = Field(min_length=1, max_length=500, description="Why; the account reads it.")


class Decided(BaseModel):
    complaint_id: UUID = Field(description="The complaint.")
    status: str = Field(description="Its status after the decision.")


COMPLAINTS: Final = ToolSpec(
    name=f"{TOOLSET}.complaints", toolset=TOOLSET,
    description="List complaints by status and words, with the counts per status.",
    input=ComplaintsIn, output=ComplaintsOut, effect=ToolEffect.READ, result_budget=4_000,
    timeout=timedelta(seconds=15), operator=True, mcp=False,
)  # fmt: skip
COMPLAINT: Final = ToolSpec(
    name=f"{TOOLSET}.complaint", toolset=TOOLSET,
    description=(
        "Read a complaint: the reporter's words, its history, the reported account's status "
        "and earlier complaints about it."
    ),
    input=ComplaintIn, output=ComplaintReadOut, effect=ToolEffect.READ,
    provenance=Provenance.MESSAGE_FOREIGN, result_budget=6_000,
    timeout=timedelta(seconds=15), operator=True, mcp=False,
)  # fmt: skip
SETTLE_WORDING: Final = operator_wording("agent.admin.settle_complaint", {
    "en": "Decide on a complaint", "ru": "Решение по жалобе", "de": "Über Beschwerde entscheiden",
    "fr": "Statuer sur une plainte", "es": "Resolver una queja", "it": "Decidi su un reclamo",
    "pt-BR": "Decidir sobre uma reclamação", "nl": "Over klacht beslissen",
    "tr": "Şikâyeti karara bağla",
    "ar": "البت في شكوى", "hi": "शिकायत पर निर्णय", "id": "Putuskan keluhan", "ja": "苦情への判断",
    "ko": "신고 처리", "vi": "Xử lý khiếu nại", "zh-Hant": "處理檢舉",
}, text=True)  # fmt: skip
SANCTION_WORDING: Final = operator_wording("agent.admin.sanction", {
    "en": "Sanction a reported account", "ru": "Санкция к аккаунту из жалобы",
    "de": "Gemeldetes Konto sanktionieren", "fr": "Sanctionner le compte signalé",
    "es": "Sancionar la cuenta denunciada", "it": "Sanziona l'account segnalato",
    "pt-BR": "Sancionar a conta denunciada", "nl": "Gemeld account sanctioneren",
    "tr": "Şikâyet edilen hesaba yaptırım", "ar": "معاقبة الحساب المُبلَّغ عنه",
    "hi": "रिपोर्ट किए गए खाते पर कार्रवाई", "id": "Sanksi akun yang dilaporkan",
    "ja": "通報されたアカウントへの措置", "ko": "신고된 계정 제재",
    "vi": "Xử phạt tài khoản bị báo cáo",
    "zh-Hant": "處分被檢舉帳戶",
}, text=True)  # fmt: skip
SETTLE: Final = ToolSpec(
    name="admin.settle_complaint", toolset=TOOLSET,
    description=(
        "Move a complaint's status with a resolution; the reporter is told at once. Waits for "
        "the operator's approval."
    ),
    input=SettleIn, output=Decided, effect=ToolEffect.WRITE,
    reversibility=Reversibility.IRREVERSIBLE, result_budget=300,
    timeout=timedelta(seconds=30), previews=(SETTLE_WORDING,), operator=True, mcp=False,
)  # fmt: skip
SANCTION: Final = ToolSpec(
    name="admin.sanction", toolset=TOOLSET,
    description=(
        "Restrict, block or return the account a complaint reports, telling it why. Waits for "
        "the operator's approval."
    ),
    input=SanctionIn, output=Decided, effect=ToolEffect.WRITE,
    reversibility=Reversibility.COMPENSABLE, result_budget=300,
    timeout=timedelta(seconds=30), previews=(SANCTION_WORDING,), operator=True, mcp=False,
)  # fmt: skip
MODERATION_TOOLS: Final = (COMPLAINTS, COMPLAINT, SETTLE, SANCTION)


def _complaint(item: ComplaintFacts) -> ComplaintOut:
    return ComplaintOut(
        id=item.id, reference=item.reference, reporter=item.reporter_name,
        target_type=item.target_type, target_id=item.target_id, target=item.target_name,
        reason=item.reason, status=item.status, created_at=item.created_at,
    )  # fmt: skip


class _Queue:
    def __init__(self, complaints: AdminComplaints) -> None:
        self._complaints = complaints

    async def list(
        self, arguments: ComplaintsIn, context: ToolContext
    ) -> ToolResult[ComplaintsOut]:
        del context
        page = await self._complaints.list(
            AdminQuery(
                status=str(arguments.status), query=arguments.query or None, limit=arguments.limit
            )
        )
        found = [_complaint(item) for item in page.items]
        return ToolResult(ComplaintsOut(complaints=found, counts=dict(page.counts)))

    async def read(
        self, arguments: ComplaintIn, context: ToolContext
    ) -> ToolResult[ComplaintReadOut]:
        del context
        try:
            detail = await self._complaints.detail(arguments.complaint_id)
        except AppError:
            return ToolResult.failed(ToolErrorCode.NOT_FOUND)
        complaint = detail.complaint
        return ToolResult(
            ComplaintReadOut(
                complaint=_complaint(complaint),
                description=complaint.description,
                resolution=complaint.resolution,
                history=[
                    StepOut(
                        at=step.created_at, kind=step.kind, text=step.body, internal=step.internal
                    )
                    for step in detail.events
                ],
                target_status=detail.target_status,
                target_earlier=[
                    f"{item.reference} {item.status}" for item in detail.target_history
                ],
            )
        )

    async def describe_settle(self, arguments: SettleIn) -> Planned:
        complaint = (await self._complaints.detail(arguments.complaint_id)).complaint
        return Planned(
            (str(complaint.id),), f"{complaint.reference} — {complaint.target_name}",
            arguments.status.value,
            {"complaint_id": str(complaint.id), "status": arguments.status.value},
            text=arguments.resolution or None,
        )  # fmt: skip

    async def settle(self, data: dict[str, JsonValue]) -> Decided:
        complaint_id = UUID(str(data["complaint_id"]))
        resolution = None if data.get("text") is None else str(data["text"])
        detail = await self._complaints.change_status(
            complaint_id, StatusChange(str(data["status"]), resolution)
        )
        return Decided(complaint_id=complaint_id, status=detail.complaint.status)

    async def describe_sanction(self, arguments: SanctionIn) -> Planned:
        complaint = (await self._complaints.detail(arguments.complaint_id)).complaint
        return Planned(
            (str(complaint.id),), f"{complaint.target_name} ({complaint.reference})",
            arguments.kind, {"complaint_id": str(complaint.id), "kind": arguments.kind},
            text=arguments.reason,
        )  # fmt: skip

    async def sanction(self, data: dict[str, JsonValue]) -> Decided:
        complaint_id = UUID(str(data["complaint_id"]))
        kind = SANCTIONS.get(str(data["kind"]))
        if kind is None:
            raise AppError("complaint_sanction_invalid", HTTPStatus.UNPROCESSABLE_ENTITY)
        detail = await self._complaints.sanction(complaint_id, Sanction(kind, str(data["text"])))
        return Decided(complaint_id=complaint_id, status=detail.complaint.status)


def moderation_tools(
    complaints: AdminComplaints, ledger: tuple[Transactions, ActionItems]
) -> tuple[AgentTool, ...]:
    """The operator's complaint queue: list, read, decide and sanction on cards."""
    queue = _Queue(complaints)
    return (
        ReadTool(COMPLAINTS, operator_only(queue.list)),
        ReadTool(COMPLAINT, operator_only(queue.read)),
        OperatorWrite(SETTLE, (queue.describe_settle, queue.settle), ledger).tool(),
        OperatorWrite(SANCTION, (queue.describe_sanction, queue.sanction), ledger).tool(),
    )
