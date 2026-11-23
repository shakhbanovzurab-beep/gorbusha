"""Mail's contracts with the rest of the platform: a mailbox made for a new account."""

from dataclasses import dataclass
from typing import Final, Protocol
from uuid import UUID

from gorbusha.core.kernel.homes import Home
from gorbusha.core.ports.keys import PortKey


@dataclass(frozen=True, slots=True)
class MailboxRequest:
    """The account a mailbox is made for, and the fields its address comes from."""

    home: Home
    org_id: UUID
    user_id: UUID
    slug: str
    name: str
    kind: str


class MailboxProvisioner(Protocol):
    """Creates the account's mailbox and connects it to the platform's mail transport."""

    async def provision(self, request: MailboxRequest) -> None:
        """Make the account's mailbox ready; a failure leaves a retryable row, never raises."""
        ...


MAILBOX_PROVISIONER: Final = PortKey[MailboxProvisioner]("mail.provisioner")
