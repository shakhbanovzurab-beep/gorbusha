"""The mail slice as composition sees it (G8.11): the account mailbox and its provider."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from typing import Final

import httpx

from gorbusha.core.crypto.key_ring import FernetKeyRing
from gorbusha.core.features import CoreServices, FeatureModule, FeatureParts
from gorbusha.core.idempotency.action_items import ActionItems
from gorbusha.features.mail.application.mail import Mail, MailParts
from gorbusha.features.mail.application.provisioning import MailboxProvisioner
from gorbusha.features.mail.channels.agent_specs import MAIL_TOOLS
from gorbusha.features.mail.channels.agent_tools import mail_tools
from gorbusha.features.mail.channels.http.mailbox import build_mailbox_router
from gorbusha.features.mail.channels.http.messages import build_mail_router
from gorbusha.features.mail.contracts import MAILBOX_PROVISIONER
from gorbusha.features.mail.infrastructure.message_records import Attachment, Folder, Message
from gorbusha.features.mail.infrastructure.records import Mailbox
from gorbusha.features.mail.settings import TimewebMailSettings


@asynccontextmanager
async def build(services: CoreServices) -> AsyncIterator[FeatureParts]:
    """Bind the account mailbox provisioner and its read/retry routes."""
    settings = services.settings.features.get(TimewebMailSettings)
    crypto = services.settings.crypto
    keys = FernetKeyRing.from_settings(crypto) if crypto.fernet_key is not None else None
    async with httpx.AsyncClient(base_url=str(settings.timeweb_api_url)) as client:
        mailboxes = MailboxProvisioner(services.transactions, settings, keys, client)
        mail = Mail(
            services.transactions,
            MailParts(
                settings,
                keys,
                services.objects,
                services.ports,
                lambda: datetime.now(UTC),
            ),
        )
        yield FeatureParts(
            http_routers=(
                build_mailbox_router(mailboxes, services.transactions, services.ports),
                build_mail_router(mail, services.transactions, services.ports),
            ),
            agent_tools=mail_tools(
                mail, ActionItems(services.effects, services.outbox), services.transactions
            ),
            provides=(MAILBOX_PROVISIONER.bind(mailboxes),),
        )


MAIL: Final = FeatureModule(
    name="mail",
    build=build,
    models=(Mailbox, Folder, Message, Attachment),
    agent_tools=MAIL_TOOLS,
    settings=(TimewebMailSettings,),
)
