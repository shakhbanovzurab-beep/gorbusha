"""A member's file in a workspace: handed over, or withdrawn when it is deleted."""

from dataclasses import dataclass
from typing import Final, Protocol
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.ports.keys import PortKey
from gorbusha.features.workspaces.domain.access import AccessLevel


@dataclass(frozen=True, slots=True)
class TransferredFile:
    """A file handed over to a workspace: its knowledge item there and the level it keeps.

    The item's grants now stand under the file, so the owner of the file writes `level`
    into the file's row and the same people of the workspace keep reading it.
    """

    item_id: UUID
    level: AccessLevel


class KnowledgeTransfer(Protocol):
    """A member's shared file as files changes it: handed over to the workspace or deleted."""

    async def transfer(
        self, session: AsyncSession, org_id: UUID, file_id: UUID, actor_id: UUID
    ) -> TransferredFile:
        """Make the actor's personal item of the file the workspace's upload, in this transaction.

        The transaction's scope names the receiving workspace. The file's items in every
        other workspace are withdrawn and one `file_transferred` audit row is written. A
        missing workspace or a non-member answers 404, a suspended workspace 423, a file the
        actor has not shared there 409 `share_first`; a repeat answers the same item.
        """
        ...

    async def withdraw(self, session: AsyncSession, file_id: UUID, owner_id: UUID) -> None:
        """Take the owner's deleted personal file out of every workspace it was shared in.

        The transaction runs in the owner's scope, which sees their active workspaces, where
        every item of the file lives. A repeat finds nothing left to withdraw.
        """
        ...


KNOWLEDGE_TRANSFER: Final = PortKey[KnowledgeTransfer]("workspaces.knowledge_transfer")
