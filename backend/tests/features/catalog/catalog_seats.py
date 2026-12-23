"""A supplier with three catalogue products, as Leo's catalogue tools read it (ADR 0098 LO-D4)."""

import uuid

from prometheus_client import CollectorRegistry

from gorbusha.core.agent_tools.events import ActionItemExecuted
from gorbusha.core.events.catalog import EventTypes
from gorbusha.core.events.outbox import EventOutbox
from gorbusha.core.idempotency.action_items import ActionItems
from gorbusha.core.idempotency.ledger import EffectLedger
from gorbusha.core.idempotency.metrics import EffectKeyMetrics
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.tasks.declaration import TaskDeclaration
from gorbusha.core.tasks.payloads import TaskPayload
from gorbusha.features.catalog.contracts.events import CATALOG_EVENTS
from gorbusha.features.catalog.infrastructure.records import CatalogProduct
from gorbusha.features.workspaces.contracts import ACCOUNT_READER
from gorbusha.features.workspaces.infrastructure.account_reader import AccountDirectory
from gorbusha.features.workspaces.infrastructure.organization_records import (
    Membership,
    Organization,
)
from tests.harness.database_access import DatabaseAccess

PRODUCTS = ("Phone 0", "Phone 1", "Phone 2")


class QueuedTasks:
    """The catalogue's queue, keeping what it was asked to run."""

    def __init__(self) -> None:
        self.sent: list[tuple[str, TaskPayload]] = []

    async def send[P: TaskPayload](self, task: TaskDeclaration[P], payload: P) -> str:
        self.sent.append((task.name, payload))
        return f"task-{len(self.sent)}"


def account_ports() -> PortDirectory:
    """The ports Leo's catalogue tools read the account's side through."""
    ports = PortDirectory()
    ports.install([ACCOUNT_READER.bind(AccountDirectory())])
    return ports


def catalog_outbox() -> EventOutbox:
    """The outbox that knows the catalogue's events."""
    return EventOutbox(EventTypes(CATALOG_EVENTS))


def action_items() -> ActionItems:
    """Each item's effect once, with its audit event."""
    ledger = EffectLedger(EffectKeyMetrics(CollectorRegistry()))
    return ActionItems(ledger, EventOutbox(EventTypes([ActionItemExecuted])))


async def account(db: DatabaseAccess, kind: str) -> tuple[uuid.UUID, uuid.UUID]:
    """A supplier with three Acme phones, or a store; the account and its head."""
    user, org = uuid.uuid4(), uuid.uuid4()
    async with db.transactions.begin(TenancyScope(user, org)) as session:
        session.add(
            Organization(
                id=org, slug=f"{kind}-{org.hex[:8]}", name=kind, kind=kind, created_by=user
            )
        )
        await session.flush()
        session.add(
            Membership(id=uuid.uuid4(), org_id=org, user_id=user, role="owner", job_title="head")
        )
        if kind == "supplier":
            for name in PRODUCTS:
                session.add(
                    CatalogProduct(
                        id=uuid.uuid4(), org_id=org, key=f"acme|{name.lower()}", name=name,
                        brand="Acme", category="phones",
                    )
                )  # fmt: skip
    return org, user
