"""Building deletion for the process: the route, the saga, its sweeps and identity's handler."""

from gorbusha.core.account_data.handlers import ACCOUNT_DATA_HANDLERS
from gorbusha.core.features import CoreServices, FeatureParts
from gorbusha.features.identity.application.account_data import IdentityAccountData
from gorbusha.features.identity.application.deletion import Deletions
from gorbusha.features.identity.application.erasure import Erasure
from gorbusha.features.identity.channels.deletion_tasks import (
    DELETION_JOBS,
    DUE_SOURCES,
    deletion_task_handlers,
)
from gorbusha.features.identity.channels.http.cookies import CookiePolicy
from gorbusha.features.identity.channels.http.deletion import build_deletion_router
from gorbusha.features.identity.emails.deletion_scheduled import DELETION_SCHEDULED
from gorbusha.features.identity.infrastructure.account_markers import AccountMarkers
from gorbusha.features.identity.infrastructure.deletion_metrics import DeletionMetrics
from gorbusha.features.identity.infrastructure.directory import Directory
from gorbusha.features.identity.infrastructure.password_hasher import PasswordHasher


def deletion_parts(
    services: CoreServices,
    directory: Directory,
    markers: AccountMarkers,
    access: tuple[PasswordHasher, CookiePolicy],
) -> FeatureParts:
    """What deletion adds to identity's parts."""
    hasher, cookies = access
    deletions = Deletions(services.transactions, markers, services.outbox, (services.email, hasher))
    erasure = Erasure(
        services.transactions, services.ports, services.outbox, DeletionMetrics(services.registry)
    )
    storage = (services.objects, services.uploads)
    handler = IdentityAccountData(services.transactions, directory, storage)
    return FeatureParts(
        http_routers=(
            build_deletion_router(deletions, services.ports, services.rate_limiter, cookies),
        ),
        task_handlers=deletion_task_handlers(erasure, directory, services.tasks),
        due_sources=DUE_SOURCES,
        periodic_jobs=DELETION_JOBS,
        email_templates=(DELETION_SCHEDULED,),
        provides=(ACCOUNT_DATA_HANDLERS.bind(handler),),
    )
