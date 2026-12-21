"""The public invoice link: `GET /v1/invoices/{token}` answers the PDF itself.

The link stays in the address bar, so whoever has it can pass it on for three days. An
unknown or expired link is sent to the cabinet page that explains it in the visitor's language.
"""

from datetime import timedelta
from http import HTTPStatus
from typing import Annotated, Final

from fastapi import APIRouter, Depends, Path, Response
from fastapi.responses import RedirectResponse

from gorbusha.core.kv.rate_limits import RateLimit, RateLimiter
from gorbusha.core.web.pdf import pdf_response
from gorbusha.core.web.rate_limit import rate_limited
from gorbusha.features.invoices.application.links import InvoiceLinkStore

OPEN_LIMIT: Final = RateLimit("invoices.open", 30, timedelta(minutes=1), 30)
UNAVAILABLE_PAGE: Final = "/app/invoice-unavailable"


def build_public_router(links: InvoiceLinkStore, limiter: RateLimiter, base: str) -> APIRouter:
    """The one public read of an invoice link."""
    router = APIRouter(prefix="/v1/invoices", tags=["invoices"])
    unavailable = f"{base.rstrip('/')}{UNAVAILABLE_PAGE}"

    @router.get(
        "/{token}",
        dependencies=[Depends(rate_limited(limiter, OPEN_LIMIT))],
        response_class=Response,
        responses={
            HTTPStatus.OK: {"content": {"application/pdf": {}}},
            HTTPStatus.SEE_OTHER: {"description": "The link is unknown or expired."},
        },
    )
    async def open_invoice(
        token: Annotated[str, Path(min_length=20, max_length=128)],
    ) -> Response:
        """The invoice PDF behind a shared link, inline in the browser."""
        opened = await links.open(token)
        if opened is None:
            return RedirectResponse(unavailable, status_code=HTTPStatus.SEE_OTHER)
        return pdf_response(opened.pdf, opened.filename)

    return router
