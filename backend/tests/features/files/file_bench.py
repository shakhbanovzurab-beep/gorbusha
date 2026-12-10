"""The File Manager over the upload bench: files made from real uploads, the access policy,
the outbox, downloads with an edge base and support's hidden files.
"""

import uuid
from collections.abc import AsyncIterator, Collection, Mapping
from dataclasses import dataclass

import httpx
import pytest_asyncio
from prometheus_client import CollectorRegistry
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.agent_tools.events import ActionItemExecuted
from gorbusha.core.documents.extraction import DocumentReader
from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.domain_event import DomainEvent
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.events.records import OutboxMessage
from gorbusha.core.idempotency.action_items import ActionItems
from gorbusha.core.idempotency.ledger import EffectLedger
from gorbusha.core.idempotency.metrics import EffectKeyMetrics
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.billing.contracts import ENTITLEMENTS
from gorbusha.features.files.application.downloads import Downloads
from gorbusha.features.files.application.file_content import FileContent
from gorbusha.features.files.application.file_edits import FileEdits
from gorbusha.features.files.application.file_manager import FileManager
from gorbusha.features.files.application.file_reader import FilesReader
from gorbusha.features.files.application.file_transfer import FileTransfers
from gorbusha.features.files.application.file_views import FileView
from gorbusha.features.files.application.folders import Folders
from gorbusha.features.files.application.hidden_files import HiddenFiles
from gorbusha.features.files.application.leo_use import LeoUse
from gorbusha.features.files.application.leo_watch import LeoWatch
from gorbusha.features.files.application.quota_watch import QuotaWatch
from gorbusha.features.files.application.shares import Shares
from gorbusha.features.files.application.support_files import SupportFiles
from gorbusha.features.files.application.upload_rules import UploadRequest
from gorbusha.features.files.channels.agent_tool_content import FileContentWrites
from gorbusha.features.files.channels.agent_tool_reads import FileReads
from gorbusha.features.files.channels.agent_tool_writes import FileWrites
from gorbusha.features.files.domain.purposes import UploadPurpose
from gorbusha.features.files.infrastructure.quota_metrics import QuotaMetrics
from gorbusha.features.files.infrastructure.upload_records import StorageUsageRecord
from gorbusha.features.files.module import FILES
from gorbusha.features.identity.application.operator_journal import OperatorJournal
from gorbusha.features.identity.contracts import (
    ACCOUNT_PROFILE_READER,
    ADMIN_GATE,
    AUTHENTICATOR,
    IDENTITY_EVENTS,
    OPERATOR_AUDIT,
    AccountProfile,
    Principal,
)
from gorbusha.features.workspaces.application.access_policy import WorkspaceAccessPolicy
from gorbusha.features.workspaces.application.knowledge_transfer import WorkspaceKnowledgeTransfer
from gorbusha.features.workspaces.contracts import ACCESS_POLICY, KNOWLEDGE_TRANSFER
from gorbusha.features.workspaces.infrastructure.audit_log import WorkspaceAuditLog
from gorbusha.features.workspaces.module import WORKSPACES
from tests.core.email.bench import mail_bench
from tests.features.billing.catalogue_bench import BenchGate
from tests.features.billing.people_bench import BearerOfTheTest
from tests.features.files.upload_bench import UploadBench
from tests.support.profiles import names_by_profile

EDGE = "https://gorbusha.tech/dl"
SHARE_BASE = "https://gorbusha.tech"
PERSON_EMAIL = "person@gorbusha.example"


class NoShortener:
    """The tests keep the full link; clck.ru is not called from the suite."""

    async def shorten(self, url: str) -> str | None:
        del url
        return None


class Profiles:
    """Every person of the bench reads English mail at one address."""

    async def profile(self, session: AsyncSession, user_id: uuid.UUID) -> AccountProfile | None:
        """The person's profile with the bench's address."""
        del session, user_id
        return AccountProfile("Person", "en", None, None, PERSON_EMAIL)

    async def names(
        self, session: AsyncSession, user_ids: Collection[uuid.UUID]
    ) -> Mapping[uuid.UUID, str]:
        """Each person's profile name."""
        return await names_by_profile(self.profile, session, user_ids)


@dataclass(frozen=True, slots=True)
class FileBench:
    """The File Manager's services over one slot."""

    uploads: UploadBench
    ports: PortDirectory
    outbox: EventOutbox
    manager: FileManager
    folders: Folders
    downloads: Downloads
    shares: Shares
    transfers: FileTransfers
    hidden: HiddenFiles
    support: SupportFiles
    watch: QuotaWatch
    leo: LeoUse
    leo_watch: LeoWatch
    reader: FilesReader
    reads: FileReads
    writes: FileWrites
    content_writes: FileContentWrites
    registry: CollectorRegistry

    async def uploaded(self, who: Principal, name: str, body: bytes) -> uuid.UUID:
        """A ready File Manager upload of `body`."""
        request = UploadRequest(UploadPurpose.FILE_MANAGER, name, "application/pdf", len(body))
        view = await self.uploads.service.create(who, request)
        [link] = view.links
        async with httpx.AsyncClient() as client:
            answer = await client.put(
                link.request.url, content=body, headers=dict(link.request.headers)
            )
        assert answer.status_code == 200, answer.text
        await self.uploads.service.complete(who, view.id)
        return view.id

    async def file(self, who: Principal, name: str, body: bytes) -> FileView:
        """A file of the person's File Manager, made from a real upload."""
        [view] = await self.manager.register(who, [await self.uploaded(who, name, body)], None)
        return view

    async def used(self, who: Principal) -> int:
        """The person's used bytes."""
        scope = TenancyScope(who.home, who.user_id)
        async with self.uploads.transactions.begin(scope, read_only=True) as session:
            row = await session.get(StorageUsageRecord, who.user_id)
        return 0 if row is None else row.used_bytes

    async def events(self, who: Principal) -> list[str]:
        """The types of the events written for the person, in order."""
        scope = TenancyScope(who.home, who.user_id)
        async with self.uploads.transactions.begin(scope, read_only=True) as session:
            rows = await session.scalars(
                select(OutboxMessage.event_type)
                .where(OutboxMessage.user_id == who.user_id)
                .order_by(OutboxMessage.id)
            )
            return list(rows)

    async def leo_events(self, who: Principal) -> list[tuple[uuid.UUID, bool]]:
        """The person's `files.leo_use.changed` events in order: the file and whether used."""
        scope = TenancyScope(who.home, who.user_id)
        async with self.uploads.transactions.begin(scope, read_only=True) as session:
            payloads = await session.scalars(
                select(OutboxMessage.payload)
                .where(
                    OutboxMessage.user_id == who.user_id,
                    OutboxMessage.event_type == "files.leo_use.changed",
                )
                .order_by(OutboxMessage.id)
            )
            return [(uuid.UUID(str(p["file_id"])), bool(p["used"])) for p in payloads]


@pytest_asyncio.fixture
async def file_bench(upload_bench: UploadBench) -> AsyncIterator[FileBench]:
    """The File Manager over the upload bench; downloads point at the edge, bearer and admin
    sessions are the test's."""
    transactions = upload_bench.transactions
    events: list[type[DomainEvent]] = [
        *FILES.events,
        *WORKSPACES.events,
        *IDENTITY_EVENTS,
        ActionItemExecuted,
    ]
    outbox = EventOutbox(EventTypes(events))
    registry = CollectorRegistry()
    ports = PortDirectory()
    policy = WorkspaceAccessPolicy(outbox, WorkspaceAuditLog())
    transfer = WorkspaceKnowledgeTransfer(outbox, WorkspaceAuditLog())
    ports.install([
        ENTITLEMENTS.bind(upload_bench.plan), ACCESS_POLICY.bind(policy),
        KNOWLEDGE_TRANSFER.bind(transfer),
        AUTHENTICATOR.bind(BearerOfTheTest()), ADMIN_GATE.bind(BenchGate()),
        ACCOUNT_PROFILE_READER.bind(Profiles()), OPERATOR_AUDIT.bind(OperatorJournal(outbox)),
    ])  # fmt: skip
    mail = mail_bench(transactions, smtp_port=1).port
    metrics = QuotaMetrics(registry)
    watch = QuotaWatch(transactions, (ports, outbox, mail, metrics), upload_bench.clock)
    leo = LeoUse(ports, outbox)
    leo_watch = LeoWatch(transactions, (ports, leo, mail, metrics), upload_bench.clock)
    edits = FileEdits(ports, outbox, leo)
    folders = Folders(transactions, (ports, leo))
    reader = FilesReader(transactions, (ports, upload_bench.storage.objects))
    items = ActionItems(EffectLedger(EffectKeyMetrics(registry)), outbox)
    content = FileContent(ports, upload_bench.storage.objects, (outbox, edits))
    yield FileBench(
        uploads=upload_bench,
        ports=ports,
        outbox=outbox,
        manager=FileManager(transactions, (ports, outbox, upload_bench.claims, leo, edits)),
        folders=folders,
        downloads=Downloads(transactions, (upload_bench.storage.objects, ports), EDGE),
        shares=Shares(
            transactions, (upload_bench.storage.objects, EDGE), SHARE_BASE, NoShortener()
        ),
        transfers=FileTransfers(transactions, (ports, leo)),
        hidden=HiddenFiles(transactions, upload_bench.deleter, upload_bench.clock),
        support=SupportFiles(transactions, (ports, outbox, watch, leo, leo_watch)),
        watch=watch,
        leo=leo,
        leo_watch=leo_watch,
        reader=reader,
        reads=FileReads(transactions, (ports, reader, DocumentReader())),
        writes=FileWrites(transactions, (edits, folders, leo, items)),
        content_writes=FileContentWrites(transactions, (content, items)),
        registry=registry,
    )
