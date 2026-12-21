"""The invoices slice as composition sees it: shareable three-day invoice links."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Final

from gorbusha.core.features import CoreServices, FeatureModule, FeatureParts
from gorbusha.core.short_links import ClckShortener
from gorbusha.features.invoices.application.account_data import ACCOUNT_DATA
from gorbusha.features.invoices.application.links import InvoiceLinkStore
from gorbusha.features.invoices.channels.http.public import build_public_router
from gorbusha.features.invoices.channels.tasks import PERIODIC_JOBS, task_handlers
from gorbusha.features.invoices.contracts import INVOICE_LINKS
from gorbusha.features.invoices.infrastructure.records import INVOICE_MODELS


@asynccontextmanager
async def build(services: CoreServices) -> AsyncIterator[FeatureParts]:
    """The link store behind the port, its public route and its sweep."""
    base = str(services.settings.email.public_base_url)
    links = InvoiceLinkStore(services.transactions, services.objects, base, ClckShortener())
    yield FeatureParts(
        http_routers=(build_public_router(links, services.rate_limiter, base),),
        task_handlers=task_handlers(links),
        periodic_jobs=PERIODIC_JOBS,
        provides=(INVOICE_LINKS.bind(links),),
    )


INVOICES: Final = FeatureModule(
    name="invoices",
    build=build,
    models=INVOICE_MODELS,
    account_data=(ACCOUNT_DATA,),
)
