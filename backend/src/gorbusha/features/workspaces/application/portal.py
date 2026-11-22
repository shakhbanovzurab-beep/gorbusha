"""The portal role of a person: supplier, store or none (G0.2, ADR 0076).

The frontend asks this before it renders a panel. The role is derived from the person's
active account memberships: a supplier first, then a store, as the cabinet's primary
role. An operator's separate admin session is not this route's concern.
"""

from dataclasses import dataclass
from http import HTTPStatus

from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.contracts import Principal
from gorbusha.features.workspaces.contracts import ACCOUNT_READER
from gorbusha.features.workspaces.domain.accounts import AccountKind, AccountStatus

HOME: dict[AccountKind, str] = {
    AccountKind.SUPPLIER: "/app/dashboard",
    AccountKind.STORE: "/store/dashboard",
}


@dataclass(frozen=True, slots=True)
class PortalAccess:
    """The roles a person may enter and the home of the first one."""

    role: str
    roles: tuple[str, ...]
    home: str


class Portal:
    """Reads the person's account memberships and turns them into portal roles."""

    def __init__(self, transactions: HomeTransactions, ports: PortDirectory) -> None:
        self._transactions = transactions
        self._ports = ports

    async def access(self, principal: Principal) -> PortalAccess:
        """The person's portal roles; 403 when they belong to no account."""
        accounts = self._ports.get(ACCOUNT_READER)
        async with self._transactions.begin(
            TenancyScope(principal.home, principal.user_id), read_only=True
        ) as session:
            memberships = await accounts.memberships(session, principal.user_id)
        usable = [
            membership for membership in memberships if membership.status is AccountStatus.ACTIVE
        ]
        found = {membership.kind for membership in usable}
        roles = [kind.value for kind in (AccountKind.SUPPLIER, AccountKind.STORE) if kind in found]
        if not roles:
            if memberships:
                raise AppError("account_blocked", HTTPStatus.FORBIDDEN)
            raise AppError("no_portal_access", HTTPStatus.FORBIDDEN)
        primary = AccountKind(roles[0])
        return PortalAccess(role=roles[0], roles=tuple(roles), home=HOME[primary])
