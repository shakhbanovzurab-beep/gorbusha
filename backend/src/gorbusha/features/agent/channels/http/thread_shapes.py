"""HTTP shapes of a thread's history and its answer parts."""

from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, TypeAdapter

from gorbusha.core.agent_tools.sources import SourceKind
from gorbusha.features.agent.application.history import MessageView
from gorbusha.features.agent.channels.http.actions import ProposalOut
from gorbusha.features.agent.channels.http.clarification_shapes import ClarificationOut
from gorbusha.features.agent.channels.http.shapes import Out
from gorbusha.features.agent.domain.feedback import Rating
from gorbusha.features.agent.domain.threads import AnswerStatus, HistoryRole, StepStatus


class StepOut(Out):
    """A step of an answer: the tool's name or a reasoning code, the argument it showed, how it
    ended and how long it took."""

    id: str
    activity: str
    detail: str | None
    status: StepStatus
    duration_ms: int | None


class AnswerSourceOut(Out):
    """A source of an answer, the n-th counting from one: what it is, the space it belongs to
    ("Personal" in the person's language or the workspace's name), where inside it and the
    quote the answer rests on; `highlight` stays empty while the quote is shown whole."""

    id: str
    kind: SourceKind
    title: str
    space: str
    locator: str | None
    quote: str
    highlight: list[str]


class ArtifactOut(Out):
    """A result read apart from the answer: a team chat's digest, by its reference (AG-R1)."""

    kind: Literal["chat_digest"]
    ref: str = Field(description="The digest's id; the cabinet reads it from chats.")
    alt: str = Field(description="What it is, for those who do not see it.")
    workspace_id: UUID
    chat_id: UUID


class ChartSeriesOut(Out):
    """One series of a chart: the rows' column it reads, and its label."""

    key: str
    label: str


type ChartShape = Literal[
    "line",
    "bar",
    "scatter",
    "area",
    "stacked_bar",
    "histogram",
    "box",
    "heatmap",
    "correlation",
    "bubble",
    "pie",
    "treemap",
    "waterfall",
    "funnel",
    "sankey",
    "radar",
    "candlestick",
    "gantt",
    "violin",
    "contour",
]


class ChartSpecOut(Out):
    """How to draw one of twenty charts: its shape, columns, options and the rows."""

    shape: ChartShape
    x: str | None = Field(description="The x, category or date column; null when not needed.")
    stacked: bool = False
    donut: bool = False
    orientation: Literal["vertical", "horizontal"] = "vertical"
    bins: int = 12
    size: str | None = None
    fields: dict[str, str] = Field(
        default_factory=dict,
        description="Special columns by role: open/high/low/close, source/target/value, "
        "label/start/end or x/y/value.",
    )
    series: list[ChartSeriesOut]
    rows: list[dict[str, str | int | float | None]] = Field(
        description="At most 100 rows of numbers, computed by the tool, never by the model."
    )


class ChartArtifactOut(Out):
    """A chart of the platform's numbers for the operator (AG-D10)."""

    kind: Literal["chart"]
    ref: str = Field(description="The chart's report, as `chart:<report id>`.")
    alt: str = Field(description="The chart's title, for those who do not see it.")
    spec: ChartSpecOut


class ImageArtifactOut(Out):
    """A picture Leo drew for the operator (AG-D10), read from `/v1/admin/agent/images/{ref}`."""

    kind: Literal["image"]
    ref: str = Field(description="The picture's id.")
    alt: str = Field(description="The picture's caption, for those who do not see it.")
    width: int = Field(gt=0, description="Its width in pixels, to hold its place.")
    height: int = Field(gt=0, description="Its height in pixels.")


type AnyArtifactOut = Annotated[
    ArtifactOut | ChartArtifactOut | ImageArtifactOut, Field(discriminator="kind")
]
ARTIFACTS: TypeAdapter[AnyArtifactOut] = TypeAdapter(AnyArtifactOut)


class QuestionAttachmentOut(Out):
    """A file attached to a question."""

    id: UUID
    name: str
    size: int
    type: str


class MessageOut(Out):
    """A row of the history: a question, an answer (with how it ended, the steps it took, its
    sources and its cards) or a server's note (with the card it tells about)."""

    id: UUID
    role: HistoryRole
    text: str
    status: AnswerStatus | None
    created_at: datetime
    duration_ms: int | None
    steps: list[StepOut]
    sources: list[AnswerSourceOut]
    actions: list[ProposalOut] = Field(description="The cards the answer proposed, as they stand.")
    artifacts: list[AnyArtifactOut] = Field(description="What the tools handed over, by reference.")
    feedback: Rating | None = Field(description="The person's rating of the answer, if any.")
    attachments: list[QuestionAttachmentOut] = Field(
        description="The files attached to a question."
    )
    failure: str | None = Field(description="Why the answer failed; null when it did not.")
    clarification: ClarificationOut | None = Field(
        description="The clarifying question this answer asked, when it asked one."
    )


def message_out(view: MessageView) -> MessageOut:
    """A message as the cabinet reads it."""
    steps = [
        StepOut(
            id=step.id, activity=step.activity, detail=step.detail,
            status=StepStatus(step.status), duration_ms=step.duration_ms,
        )
        for step in view.steps
    ]  # fmt: skip
    return MessageOut(
        id=view.id, role=view.role, text=view.text, status=view.status,
        created_at=view.created_at, duration_ms=view.duration_ms, steps=steps,
        sources=[
            AnswerSourceOut(
                id=source.id, kind=source.kind, title=source.title, space=source.space,
                locator=source.locator, quote=source.quote, highlight=[],
            )
            for source in view.sources
        ],
        actions=[ProposalOut.model_validate(card) for card in view.actions],
        artifacts=[ARTIFACTS.validate_python(artifact) for artifact in view.artifacts],
        feedback=view.feedback,
        attachments=[QuestionAttachmentOut.model_validate(item) for item in view.attachments],
        failure=view.failure,
        clarification=(
            None
            if view.clarification is None
            else ClarificationOut.model_validate(view.clarification)
        ),
    )  # fmt: skip
