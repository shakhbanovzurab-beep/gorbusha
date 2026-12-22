"""Telling the devices of an account that has no cabinet open about a call (ADR 0112).

Messaging declares the port because it knows when a call rings and ends; notifications binds
it and turns the alert into Web Push. The path skips the outbox on purpose: a ring that comes
five seconds late is worth less than one that is sometimes lost, and the missed call stays in
the thread as a message either way.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Final, Literal, Protocol
from uuid import UUID

from gorbusha.core.ports.keys import PortKey

type CallPhase = Literal["ringing", "missed", "over"]


@dataclass(frozen=True, slots=True)
class CallAlert:
    """What a device shows about a call to `recipient_org_id`."""

    call_id: UUID
    conversation_id: UUID
    recipient_org_id: UUID
    recipient_panel: Literal["dashboard", "store"]
    caller_name: str
    media: Literal["audio", "video"]
    phase: CallPhase
    # Когда вызов перестаёт звонить: позже push уже не нужен.
    expires_at: datetime


class CallAlerts(Protocol):
    """Reaches the recipient's devices; never fails the call."""

    async def notify(self, alert: CallAlert) -> None:
        """Queue the alert for every device of the account's people."""
        ...


CALL_ALERTS: Final = PortKey[CallAlerts]("messaging.call_alerts")
