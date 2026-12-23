"""The mail slice as composition sees it (G8.11, ADR 0100): the mailbox, its client and Leo."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Final
from uuid import UUID

import httpx

from gorbusha.core.account_data.handlers import ACCOUNT_DATA_HANDLERS
from gorbusha.core.crypto.key_ring import FernetKeyRing
from gorbusha.core.documents.extraction import DocumentReader
from gorbusha.core.features import CoreServices, FeatureModule, FeatureParts, QueueCompanion
from gorbusha.core.idempotency.action_items import ActionItems
from gorbusha.core.tasks.queues import TaskQueue
from gorbusha.features.mail.application.account_data import MAIL_ACCOUNT_DATA, MailAccountData
from gorbusha.features.mail.application.changes import MailChanges
from gorbusha.features.mail.application.contacts import MailContacts
from gorbusha.features.mail.application.drafts import MailDrafts
from gorbusha.features.mail.application.leo_assist import LeoAssist
from gorbusha.features.mail.application.leo_reading import LeoReading
from gorbusha.features.mail.application.leo_style import LeoStyle
from gorbusha.features.mail.application.leo_waiting import LeoWaiting
from gorbusha.features.mail.application.mailbox_access import MailboxGate
from gorbusha.features.mail.application.organizing import MailOrganizing
from gorbusha.features.mail.application.provisioning import MailboxProvisioner
from gorbusha.features.mail.application.reads import MailReads
from gorbusha.features.mail.application.realtime import MailTopics
from gorbusha.features.mail.application.sending import MailSending
from gorbusha.features.mail.application.services import MailServices
from gorbusha.features.mail.application.sync import MailSync
from gorbusha.features.mail.application.sync_store import SyncStore
from gorbusha.features.mail.application.watcher import MailWatcher, WatchParts
from gorbusha.features.mail.channels.agent_specs import MAIL_TOOLS
from gorbusha.features.mail.channels.agent_tools import mail_tools
from gorbusha.features.mail.channels.http.drafts import build_drafts_router
from gorbusha.features.mail.channels.http.leo import build_leo_router
from gorbusha.features.mail.channels.http.mailbox import build_mailbox_router
from gorbusha.features.mail.channels.http.messages import build_mail_router
from gorbusha.features.mail.channels.http.organizing import build_organizing_router
from gorbusha.features.mail.channels.tasks import PERIODIC_JOBS, enqueuer, task_handlers
from gorbusha.features.mail.infrastructure.client_records import (
    Draft,
    DraftAttachment,
    Label,
    MessageLabel,
)
from gorbusha.features.mail.infrastructure.leo_model import MailModel
from gorbusha.features.mail.infrastructure.message_records import Attachment, Folder, Message
from gorbusha.features.mail.infrastructure.reading_records import (
    Reading,
    SenderFeedback,
    StyleProfile,
)
from gorbusha.features.mail.infrastructure.records import Mailbox
from gorbusha.features.mail.settings import TimewebMailSettings
from gorbusha.features.workspaces.contracts.mailboxes import MAILBOX_PROVISIONER


def services_of(
    core: CoreServices, settings: TimewebMailSettings, provider: httpx.AsyncClient
) -> MailServices:
    """The slice's services over the process's clients."""
    crypto = core.settings.crypto
    keys = FernetKeyRing.from_settings(crypto) if crypto.fernet_key is not None else None
    transactions, objects, ports = core.transactions, core.objects, core.ports
    gate = MailboxGate(transactions, settings, keys, provider, core.locks)
    topics = MailTopics(core.valkey)
    model = MailModel(core.ai, transactions, ports)
    reads = MailReads(transactions, objects)
    reading = LeoReading(transactions, model, enqueuer(core.tasks), topics.publish)
    drafts = MailDrafts(transactions, objects, ports)
    return MailServices(
        transactions=transactions,
        ports=ports,
        gate=gate,
        reads=reads,
        contacts=MailContacts(transactions),
        changes=MailChanges(transactions, gate),
        organizing=MailOrganizing(transactions, gate),
        drafts=drafts,
        sending=MailSending(transactions, gate, drafts, objects, core.locks),
        sync=MailSync(
            gate, SyncStore(transactions, objects), core.locks, reading.schedule, topics.publish
        ),
        topics=topics,
        reading=reading,
        waiting=LeoWaiting(transactions),
        assist=LeoAssist(
            transactions, model, reads, LeoStyle(transactions, model), (objects, DocumentReader())
        ),
    )


@asynccontextmanager
async def build(services: CoreServices) -> AsyncIterator[FeatureParts]:
    """Bind the mailbox, its client's routes and tasks, the watcher and Leo's tools."""
    settings = services.settings.features.get(TimewebMailSettings)
    crypto = services.settings.crypto
    keys = FernetKeyRing.from_settings(crypto) if crypto.fernet_key is not None else None
    async with httpx.AsyncClient(base_url=str(settings.timeweb_api_url)) as client:
        mailboxes = MailboxProvisioner(services.transactions, settings, keys, client)
        mail = services_of(services, settings, client)
        transactions, ports = services.transactions, services.ports

        async def sync(org_id: UUID) -> object:
            return await mail.sync.sync(org_id)

        watcher = MailWatcher(
            WatchParts(
                transactions,
                mail.gate,
                services.locks,
                sync,
                mail.topics.watched,
                settings.mail_watch_capacity,
            )
        )
        companions = (
            (QueueCompanion(TaskQueue.DEFAULT, watcher.running),)
            if settings.mail_watch_capacity
            else ()
        )
        yield FeatureParts(
            http_routers=(
                build_mailbox_router(mailboxes, transactions, ports),
                build_mail_router(mail, transactions, ports),
                build_organizing_router(mail, transactions, ports),
                build_drafts_router(mail, transactions, ports),
                build_leo_router(mail, transactions, ports),
            ),
            task_handlers=task_handlers(mail.reading, transactions, services.tasks),
            periodic_jobs=PERIODIC_JOBS,
            queue_companions=companions,
            agent_tools=mail_tools(mail, ActionItems(services.effects, services.outbox)),
            provides=(
                MAILBOX_PROVISIONER.bind(mailboxes),
                ACCOUNT_DATA_HANDLERS.bind(MailAccountData(transactions, services.objects)),
            ),
        )


MAIL: Final = FeatureModule(
    name="mail",
    build=build,
    models=(
        Mailbox,
        Folder,
        Message,
        Attachment,
        Label,
        MessageLabel,
        Draft,
        DraftAttachment,
        Reading,
        SenderFeedback,
        StyleProfile,
    ),
    agent_tools=MAIL_TOOLS,
    settings=(TimewebMailSettings,),
    account_data=(MAIL_ACCOUNT_DATA,),
)
