"""Making an account's mailbox at creation (G8.11).

The address is the name the admin chose, or else comes from the account's slug; the password
is generated and encrypted, and Timeweb creates the mailbox; the platform then proves the
password opens IMAP and SMTP.
A provider or transport failure never fails the account: the row stays `failed` with a
retryable code, and `POST /v1/mail/mailbox/retry` asks again.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol
from uuid import UUID

import httpx
import structlog
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from gorbusha.core.crypto.key_ring import FernetKeyRing
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.ids import new_id
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.identity.contracts.account_opening import MailboxOutcome
from gorbusha.features.mail.domain.addresses import (
    address_for,
    local_part,
    name_problem,
    new_password,
)
from gorbusha.features.mail.infrastructure.connections import (
    MailboxTransport,
    MailboxUnreachableError,
    check_transports,
)
from gorbusha.features.mail.infrastructure.records import Mailbox
from gorbusha.features.mail.infrastructure.timeweb import MailProviderRefusedError, timeweb_mail
from gorbusha.features.mail.settings import TimewebMailSettings
from gorbusha.features.workspaces.contracts.mailboxes import MailboxRequest

log = structlog.stdlib.get_logger(__name__)
ADDRESS_ATTEMPTS = 3


class Transports(Protocol):
    """The transport check the provisioner runs after the provider made the mailbox."""

    async def __call__(self, target: MailboxTransport) -> str | None: ...


@dataclass(frozen=True, slots=True)
class ProvisionStatus:
    """The outcome to record when no mailbox row was made yet."""

    org_id: UUID
    user_id: UUID
    status: str
    error: str | None
    slug: str


@dataclass(frozen=True, slots=True)
class MailboxFacts:
    """The account's mailbox as the cabinet may see it: never its password."""

    address: str
    status: str
    imap_host: str
    imap_port: int
    smtp_host: str
    smtp_port: int
    last_error: str | None


class MailboxProvisioner:
    """Creates and connects one mailbox per account."""

    def __init__(
        self,
        transactions: Transactions,
        settings: TimewebMailSettings,
        keys: FernetKeyRing | None,
        client: httpx.AsyncClient,
        checks: Transports | None = None,
    ) -> None:
        self._transactions = transactions
        self._settings = settings
        self._keys = keys
        self._client = client
        self._checks = checks or check_transports

    async def vet(self, local_part: str) -> str | None:
        """Why the admin's mailbox name cannot be made, or None: shape, reserved, taken."""
        problem = name_problem(local_part)
        if problem is not None:
            return problem
        if not self._settings.configured:
            return "provider_unavailable"
        try:
            taken = await timeweb_mail(self._settings, self._client).exists(local_part)
        except MailProviderRefusedError as error:
            return error.code
        return "mailbox_taken" if taken else None

    async def provision(self, request: MailboxRequest) -> MailboxOutcome:
        """Make the mailbox ready; every failure is recorded and returned, none escapes."""
        org_id, user_id, slug = (
            request.org_id,
            request.user_id,
            request.slug,
        )
        if not self._settings.configured:
            return await self._status(
                ProvisionStatus(org_id, user_id, "failed", "provider_unavailable", slug)
            )
        if self._keys is None:
            return await self._status(
                ProvisionStatus(org_id, user_id, "failed", "encryption_unavailable", slug)
            )
        password = new_password()
        ciphertext = self._keys.encrypt(password)
        claimed = await self._record(request, ciphertext)
        if claimed is None:
            # Имя администратора заняли между проверкой и записью: другой ящик не подставляем.
            log.warning("Имя почтового ящика уже занято", org_id=str(org_id))
            return MailboxOutcome(None, "failed", "mailbox_taken")
        address, local = claimed
        settings = self._settings
        try:
            await timeweb_mail(settings, self._client).create(local, password, request.name)
            transport_error = await self._checks(
                MailboxTransport(
                    address,
                    password,
                    settings.timeweb_imap_host,
                    settings.timeweb_imap_port,
                    settings.timeweb_smtp_host,
                    settings.timeweb_smtp_port,
                )
            )
        except (MailProviderRefusedError, MailboxUnreachableError) as error:
            return await self._status(ProvisionStatus(org_id, user_id, "failed", error.code, slug))
        except Exception:
            log.exception("Почтовый ящик аккаунта не создан", org_id=str(org_id))
            return await self._status(
                ProvisionStatus(org_id, user_id, "failed", "provision_failed", slug)
            )
        return await self._status(ProvisionStatus(org_id, user_id, "ready", transport_error, slug))

    async def retry(self, org_id: UUID, user_id: UUID) -> None:
        """Ask the provider again for an account whose mailbox was not made."""
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            row = await session.scalar(select(Mailbox).where(Mailbox.org_id == org_id))
        if row is None:
            return
        await self.provision(
            MailboxRequest(org_id, user_id, row.local_part, "Gorbusha account", "")
        )

    async def facts(self, org_id: UUID) -> MailboxFacts | None:
        """The account's mailbox, if it has one."""
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            row = await session.scalar(select(Mailbox).where(Mailbox.org_id == org_id))
        if row is None:
            return None
        return MailboxFacts(
            address=row.address,
            status=row.status,
            imap_host=row.imap_host,
            imap_port=row.imap_port,
            smtp_host=row.smtp_host,
            smtp_port=row.smtp_port,
            last_error=row.last_error,
        )

    async def _record(self, request: MailboxRequest, ciphertext: bytes) -> tuple[str, str] | None:
        """The row marked `provisioning`; the address and local part it holds, or None when
        the admin's name is taken."""
        org_id, user_id, slug = request.org_id, request.user_id, request.slug
        settings = self._settings
        domain = settings.timeweb_mail_domain or ""
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            row = await session.scalar(select(Mailbox).where(Mailbox.org_id == org_id))
            if row is not None:
                row.status, row.last_error = "provisioning", None
                row.password_ciphertext = ciphertext
                row.updated_at = datetime.now(UTC)
                await session.flush()
                return row.address, row.local_part
            chosen = request.local_part
            for attempt in range(1 if chosen else ADDRESS_ATTEMPTS):
                local = chosen or _derived(slug, org_id, attempt)
                address = address_for(domain, local)
                try:
                    async with session.begin_nested():
                        session.add(
                            Mailbox(
                                id=new_id(),
                                org_id=org_id,
                                created_by=user_id,
                                address=address,
                                local_part=local,
                                password_ciphertext=ciphertext,
                                status="provisioning",
                                imap_host=settings.timeweb_imap_host,
                                imap_port=settings.timeweb_imap_port,
                                smtp_host=settings.timeweb_smtp_host,
                                smtp_port=settings.timeweb_smtp_port,
                            )
                        )
                        await session.flush()
                except IntegrityError:
                    continue
                return address, local
        if chosen:
            return None
        raise RuntimeError("mailbox address cannot be claimed")

    async def _status(self, outcome: ProvisionStatus) -> MailboxOutcome:
        """Record the outcome on the account's row, when the row was made, and return it."""
        org_id = outcome.org_id
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            row = await session.scalar(select(Mailbox).where(Mailbox.org_id == org_id))
            if row is None:
                return MailboxOutcome(None, outcome.status, outcome.error)
            row.status, row.last_error = outcome.status, outcome.error
            row.updated_at = datetime.now(UTC)
            return MailboxOutcome(row.address, outcome.status, outcome.error)


def _derived(slug: str, org_id: UUID, attempt: int) -> str:
    """The mailbox name from the account's slug; a later attempt adds the account's id."""
    local = local_part(slug)
    if local == "account-mail":
        local = f"account-{org_id.hex[:6]}"
    if attempt:
        local = f"{local[:32]}-{org_id.hex[: 6 + attempt]}"
    return local
