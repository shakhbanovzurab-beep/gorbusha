"""The operator's ecosystem dashboard (`/v1/admin/analytics/ecosystem`, G6.4)."""

from typing import Annotated

from fastapi import APIRouter, Depends

from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.analytics.application.ecosystem import EcosystemDashboardReads
from gorbusha.features.analytics.channels.http.ecosystem_schemas import EcosystemDashboardOut
from gorbusha.features.analytics.channels.http.ecosystem_views import dashboard_of
from gorbusha.features.analytics.domain.windows import EcosystemPeriod
from gorbusha.features.identity.contracts import require_admin


def build_ecosystem_router(reads: EcosystemDashboardReads, ports: PortDirectory) -> APIRouter:
    """The operator's dashboard; only the admin's live session reads it."""
    router = APIRouter(prefix="/v1/admin/analytics", tags=["analytics"])
    dependency = require_admin(ports)

    @router.get("/ecosystem")
    async def ecosystem_dashboard(
        _admin: Annotated[None, Depends(dependency)],
        period: EcosystemPeriod = EcosystemPeriod.MONTH,
    ) -> EcosystemDashboardOut:
        """Both bases, one order funnel, the catalogue and what needs attention."""
        return dashboard_of(await reads.read(period))

    return router
