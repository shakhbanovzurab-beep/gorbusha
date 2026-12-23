"""One request-log row after every accepted open call (G5.4).

The route class wraps each handler, so a successful answer, a domain refusal and a
framework refusal all become one row. Authentication failures have no key and therefore no
row; a row keeps the key's name after the key is deleted.
"""

import time
from collections.abc import Callable, Coroutine
from typing import Any

import structlog
from fastapi import HTTPException, Request, Response
from fastapi.routing import APIRoute

from gorbusha.core.kernel.errors import AppError
from gorbusha.core.observability.log_context import bound_request_id
from gorbusha.features.api_access.application.logs import ApiLogs, LogEntry

log = structlog.stdlib.get_logger(__name__)


def logged_route(logs: ApiLogs) -> type[APIRoute]:
    """The route class of the open API: it logs the key's answer and duration."""

    class LoggedRoute(APIRoute):
        def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
            original = super().get_route_handler()

            async def handler(request: Request) -> Response:
                started = time.perf_counter()
                answer: Response | None = None
                failure_status = 500
                code: str | None = None
                try:
                    answer = await original(request)
                    return answer
                except AppError as refused:
                    code = refused.code
                    failure_status = int(refused.status)
                    raise
                except HTTPException as refused:
                    code = str(refused.detail)
                    failure_status = refused.status_code
                    raise
                finally:
                    principal = getattr(request.state, "api_key", None)
                    if principal is not None:
                        response_status = (
                            answer.status_code if answer is not None else failure_status
                        )
                        await _recorded(
                            logs,
                            LogEntry(
                                account_id=principal.account_id,
                                key_id=principal.key_id,
                                key_name=_name(request),
                                method=request.method,
                                path=request.url.path,
                                status=response_status,
                                duration_ms=round((time.perf_counter() - started) * 1000),
                                error_code=code,
                                request_id=bound_request_id(),
                                ip=request.client.host if request.client else None,
                            ),
                        )

            return handler

    return LoggedRoute


async def _recorded(logs: ApiLogs, entry: LogEntry) -> None:
    """Write the row; a failure is logged and never changes the call's answer."""
    try:
        await logs.record(entry)
    except Exception:
        log.warning("Строка журнала API не записана", path=entry.path, exc_info=True)


def _name(request: Request) -> str:
    principal = getattr(request.state, "api_key", None)
    return getattr(principal, "key_name", "Ключ")
