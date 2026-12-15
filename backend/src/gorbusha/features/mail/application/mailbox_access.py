"""The account's mailbox as the mail services use it: its servers and its password.

A refused IMAP or SMTP login means the stored password and Timeweb's disagree — the draft's
mailboxes lost theirs when two tabs provisioned at once. The platform owns the mailbox, so it
sets a new password through Timeweb's API once, under a lock, and tries again; a second
refusal marks the mailbox `failed` with `mailbox_auth_failed`, and the cabinet says so.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from http import HTTPStatus
from typing import Final
from uuid import UUID

import httpx
import structlog
from sqlalchemy import select

from gorbusha.core.crypto.key_ring import FernetKeyRing
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.kv.locks import DistributedLocks, LockOutagePolicy
from gorbusha.features.mail.domain.addresses import new_password
from gorbusha.features.mail.infrastructure.imap import (
    Credentials,
    ImapClient,
    ImapUnavailableError,
    MailboxAuthError,
)
from gorbusha.features.mail.infrastructure.records import Mailbox
from gorbusha.features.mail.infrastructure.timeweb import MailProviderRefusedError, timeweb_mail
from gorbusha.features.mail.settings import TimewebMailSettings

REPAIR_LOCK: Final = timedelta(seconds=60)
log = structlog.stdlib.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class MailboxKey:
    """The mailbox's address, owner and the servers it logs into, with its password."""

    org_id: UUID
    owner_id: UUID
    address: str
    local_part: str
    imap: Credentials
    smtp_host: str
    smtp_port: int

    @property
    def password(self) -> str:
        return self.imap.password


class MailboxGate:
    """Reads the mailbox, opens IMAP for it and repairs its password when refused."""

    def __init__(
        self,
        transactions: Transactions,
        settings: TimewebMailSettings,
        keys: FernetKeyRing | None,
        provider: httpx.AsyncClient,
        locks: DistributedLocks,
    ) -> None:
        self._transactions = transactions
        self._settings = settings
        self._keys = keys
        self._provider = provider
        self._locks = locks

    async def key(self, org_id: UUID) -> MailboxKey:
        """The ready mailbox of the account; `mailbox_unavailable` (409) otherwise."""
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            row = await session.scalar(select(Mailbox).where(Mailbox.org_id == org_id))
        if row is None or row.status != "ready" or self._keys is None:
            raise AppError("mailbox_unavailable", HTTPStatus.CONFLICT)
        password = self._keys.decrypt(row.password_ciphertext)
        return MailboxKey(
            org_id,
            row.created_by,
            row.address,
            row.local_part,
            Credentials(row.imap_host, row.imap_port, row.address, password),
            row.smtp_host,
            row.smtp_port,
        )

    async def imap[T](self, org_id: UUID, work: Callable[[ImapClient], Awaitable[T]]) -> T:
        """Run `work` with the mailbox's IMAP client, repairing the password once if refused."""
        key = await self.key(org_id)
        try:
            return await work(ImapClient(key.imap))
        except MailboxAuthError:
            repaired = await self.repair(key)
        except ImapUnavailableError as error:
            log.warning("IMAP почтового ящика недоступен", org_id=str(org_id), error=str(error))
            raise AppError("imap_unavailable", HTTPStatus.BAD_GATEWAY) from error
        try:
            return await work(ImapClient(repaired.imap))
        except MailboxAuthError as error:
            await self.fail(org_id, "mailbox_auth_failed")
            raise AppError("mailbox_auth_failed", HTTPStatus.CONFLICT) from error
        except ImapUnavailableError as error:
            raise AppError("imap_unavailable", HTTPStatus.BAD_GATEWAY) from error

    async def repair(self, key: MailboxKey) -> MailboxKey:
        """Give the mailbox a new password at Timeweb and keep it; the key with it."""
        if self._keys is None or not self._settings.configured:
            await self.fail(key.org_id, "mailbox_auth_failed")
            raise AppError("mailbox_auth_failed", HTTPStatus.CONFLICT)
        async with self._locks.hold(
            f"mail.repair.{key.org_id}", ttl=REPAIR_LOCK, outage=LockOutagePolicy.FAIL_CLOSED
        ) as lease:
            if lease is None:
                # Пароль чинит другой процесс: берём то, что он запишет.
                return await self.key(key.org_id)
            password = new_password()
            try:
                await timeweb_mail(self._settings, self._provider).set_password(
                    key.local_part, password
                )
            except MailProviderRefusedError as error:
                await self.fail(key.org_id, error.code)
                raise AppError("mailbox_auth_failed", HTTPStatus.CONFLICT) from error
            async with self._transactions.begin(TenancyScope(org_id=key.org_id)) as session:
                row = await session.scalar(select(Mailbox).where(Mailbox.org_id == key.org_id))
                if row is not None:
                    row.password_ciphertext = self._keys.encrypt(password)
                    row.last_error = None
                    row.updated_at = datetime.now(UTC)
        log.warning("Пароль почтового ящика восстановлен через Timeweb", org_id=str(key.org_id))
        return await self.key(key.org_id)

    async def fail(self, org_id: UUID, code: str) -> None:
        """Mark the mailbox failed with a code the cabinet shows."""
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            row = await session.scalar(select(Mailbox).where(Mailbox.org_id == org_id))
            if row is not None:
                row.status, row.last_error = "failed", code
                row.updated_at = datetime.now(UTC)
        log.error("Почтовый ящик отключён", org_id=str(org_id), code=code)

    async def synced(self, org_id: UUID) -> None:
        """Remember when the mailbox last synced."""
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            row = await session.scalar(select(Mailbox).where(Mailbox.org_id == org_id))
            if row is not None:
                row.last_synced_at = datetime.now(UTC)
