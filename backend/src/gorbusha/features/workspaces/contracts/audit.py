"""The workspace's audit log, appended in the caller's transaction (inv-17)."""

from dataclasses import dataclass
from typing import Final, Protocol
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.events.domain_event import EventCode
from gorbusha.core.ports.keys import PortKey
from gorbusha.features.workspaces.domain.audit import AuditAction


@dataclass(frozen=True, slots=True)
class AuditEntry:
    """One administrative action or access change; codes and ids only, no names or text."""

    org_id: UUID
    action: AuditAction
    # None — администратор платформы.
    actor_membership_id: UUID | None
    target_kind: EventCode
    target_id: UUID | None = None
    # Коды и числа: роль, ключи настроек, «10 → 12»; имена и адреса читаются при показе.
    value: EventCode | None = None


class AuditLog(Protocol):
    """Appends to the workspace audit log in the caller's transaction (inv-17)."""

    async def record(self, session: AsyncSession, entry: AuditEntry) -> None:
        """Append one row; the application role can never change or delete it."""
        ...


AUDIT_LOG: Final = PortKey[AuditLog]("workspaces.audit_log")
