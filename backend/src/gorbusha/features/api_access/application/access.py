"""The account that manages keys, webhooks and the bot."""

from dataclasses import dataclass
from uuid import UUID

from gorbusha.features.workspaces.contracts import AccountKind, Viewer


@dataclass(frozen=True, slots=True)
class ApiAccess:
    """An account whose head manages keys, webhooks and the bot."""

    account_id: UUID
    user_id: UUID
    kind: AccountKind
    viewer: Viewer
