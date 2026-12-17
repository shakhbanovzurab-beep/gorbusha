"""The complaints slice as composition sees it (moderation plan)."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Final

from gorbusha.core.features import CoreServices, FeatureModule, FeatureParts
from gorbusha.core.idempotency.action_items import ActionItems
from gorbusha.features.complaints.application.admin import AdminComplaints
from gorbusha.features.complaints.application.complaints import Complaints
from gorbusha.features.complaints.application.notify import ComplaintNotifier
from gorbusha.features.complaints.channels.agent_moderation import (
    MODERATION_TOOLS,
    moderation_tools,
)
from gorbusha.features.complaints.channels.http.admin import build_admin_router
from gorbusha.features.complaints.channels.http.tickets import build_tickets_router
from gorbusha.features.complaints.emails.notice import NOTICE
from gorbusha.features.complaints.infrastructure.records import COMPLAINT_MODELS


@asynccontextmanager
async def build(services: CoreServices) -> AsyncIterator[FeatureParts]:
    """The person's complaints and the operator's queue over one store."""
    notifier = ComplaintNotifier(services.email, services.ports)
    complaints = Complaints(services.transactions, services.ports, services.objects, notifier)
    admin = AdminComplaints(services.transactions, services.ports, services.objects, notifier)
    yield FeatureParts(
        http_routers=(
            build_tickets_router(
                complaints, services.transactions, services.ports, services.rate_limiter
            ),
            build_admin_router(admin, services.ports),
        ),
        email_templates=(NOTICE,),
        agent_tools=moderation_tools(
            admin, (services.transactions, ActionItems(services.effects, services.outbox))
        ),
    )


COMPLAINTS: Final = FeatureModule(
    name="complaints",
    build=build,
    models=COMPLAINT_MODELS,
    agent_tools=MODERATION_TOOLS,
)
