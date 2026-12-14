"""What every messaging service is built from (G4.2)."""

from dataclasses import dataclass

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.messaging.application.realtime import MessageTopics
from gorbusha.features.messaging.infrastructure.sealing import BodySeal


@dataclass(frozen=True, slots=True)
class MessagingParts:
    """The database, the ports, the outbox, the live topics and the at-rest seal."""

    transactions: Transactions
    ports: PortDirectory
    outbox: EventOutbox
    topics: MessageTopics
    seal: BodySeal
