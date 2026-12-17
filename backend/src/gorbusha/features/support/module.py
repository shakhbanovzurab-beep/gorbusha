"""The support slice as composition sees it (G7.2-G7.3).

The person's routes read only their account's tickets. The operator routes use the admin
session and the `app_operator()` transaction flag to read and write the database. Mail is
written in the same transaction as the message; the core relay sends it.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Final

from gorbusha.core.features import CoreServices, FeatureModule, FeatureParts
from gorbusha.core.idempotency.action_items import ActionItems
from gorbusha.features.support.application.notify import SupportNotifier
from gorbusha.features.support.application.operator import OperatorTickets
from gorbusha.features.support.application.tickets import Tickets
from gorbusha.features.support.channels.agent_desk import SUPPORT_DESK_TOOLS, support_desk_tools
from gorbusha.features.support.channels.agent_tools import SUPPORT_TOOLS, support_tools
from gorbusha.features.support.channels.http.operator import build_operator_router
from gorbusha.features.support.channels.http.tickets import build_tickets_router
from gorbusha.features.support.contracts import SUPPORT_EVENTS
from gorbusha.features.support.emails.ticket import ACKNOWLEDGED, REPLIED
from gorbusha.features.support.infrastructure.records import SUPPORT_MODELS


@asynccontextmanager
async def build(services: CoreServices) -> AsyncIterator[FeatureParts]:
    """Build the person's and the operator's routes over one ticket store."""
    notifier = SupportNotifier(services.email, services.ports)
    tickets = Tickets(
        services.transactions, services.ports, services.objects, notifier, services.outbox
    )
    operator = OperatorTickets(services.transactions, services.objects, notifier, services.outbox)
    yield FeatureParts(
        http_routers=(
            build_tickets_router(
                tickets, services.transactions, services.ports, services.rate_limiter
            ),
            build_operator_router(operator, services.ports),
        ),
        email_templates=(ACKNOWLEDGED, REPLIED),
        agent_tools=(
            *support_tools(tickets),
            *support_desk_tools(
                operator,
                (services.transactions, ActionItems(services.effects, services.outbox)),
            ),
        ),
    )


SUPPORT: Final = FeatureModule(
    name="support",
    build=build,
    models=SUPPORT_MODELS,
    events=SUPPORT_EVENTS,
    agent_tools=(*SUPPORT_TOOLS, *SUPPORT_DESK_TOOLS),
)
