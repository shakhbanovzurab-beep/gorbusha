"""Mail's contracts with the rest of the platform: a mailbox made for a new account."""

from dataclasses import dataclass
from typing import Final, Protocol
from uuid import UUID

from gorbusha.core.ports.keys import PortKey


@dataclass(frozen=True, slots=True)
class MailboxRequest:
    """The account a mailbox is made for, and the fields its address comes from."""

    org_id: UUID
    user_id: UUID
    slug: str
    name: str
    kind: str
    # Имя ящика, которое задал администратор; None — имя выводится из slug аккаунта.
    local_part: str | None = None


@dataclass(frozen=True, slots=True)
class MailboxOutcome:
    """What became of the account's mailbox: its address, `ready` or `failed`, and why."""

    address: str | None
    status: str
    error: str | None


class MailboxProvisioner(Protocol):
    """Creates the account's mailbox and connects it to the platform's mail transport."""

    async def vet(self, local_part: str) -> str | None:
        """Why a chosen mailbox name cannot be made (a code), or None when it can."""
        ...

    async def provision(self, request: MailboxRequest) -> MailboxOutcome:
        """Make the account's mailbox ready; a failure leaves a retryable row, never raises."""
        ...


MAILBOX_PROVISIONER: Final = PortKey[MailboxProvisioner]("mail.provisioner")
