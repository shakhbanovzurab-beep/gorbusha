"""The caller's id reaches the access line and the span (§16.2, §16.7)."""

from typing import Annotated
from uuid import uuid4

import httpx
from fastapi import APIRouter, Depends, Request
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import SimpleSpanProcessor
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
from prometheus_client import CollectorRegistry

from gorbusha.core.config.sections import WebSettings
from gorbusha.core.web.app import HttpTelemetry, build_http_app
from gorbusha.core.web.request_facts import note_caller
from tests.core.observability.capture import captured_logs

USER_ID = uuid4()


async def eu_caller(request: Request) -> None:
    """A stand-in for the authentication dependency of identity."""
    note_caller(request, USER_ID)


def router() -> APIRouter:
    routes = APIRouter(prefix="/v1/facts")

    @routes.get("/mine")
    async def mine(_: Annotated[None, Depends(eu_caller)]) -> dict[str, str]:
        """A route for a signed-in person."""
        return {"ok": "yes"}

    @routes.get("/public")
    async def public() -> dict[str, str]:
        """A route for anyone."""
        return {"ok": "yes"}

    return routes


async def test_the_caller_reaches_the_access_line_and_the_span() -> None:
    registry = CollectorRegistry()
    spans = InMemorySpanExporter()
    provider = TracerProvider(shutdown_on_exit=False)
    provider.add_span_processor(SimpleSpanProcessor(spans))
    app = build_http_app(
        WebSettings.model_validate({}), HttpTelemetry(registry, provider), [router()]
    )
    with captured_logs() as logs:
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="https://gorbusha.example"
        ) as client:
            await client.get("/v1/facts/mine")
            await client.get("/v1/facts/public")

    access = {line["route"]: line for line in logs.lines() if "route" in line}
    assert access["/v1/facts/mine"]["user_id"] == str(USER_ID)
    assert "user_id" not in access["/v1/facts/public"]
    [mine] = [span for span in spans.get_finished_spans() if "mine" in span.name]
    attributes = dict(mine.attributes or {})
    assert attributes["user.id"] == str(USER_ID)
