"""Compression at the app boundary: ordinary JSON above the threshold is gzipped."""

from fastapi import APIRouter

from tests.core.web.probe_app import build_probe_app, client_of

router = APIRouter(prefix="/v1/compression")


@router.get("/large")
async def large() -> dict[str, str]:
    """A response well above the compression threshold."""
    return {"text": "товар " * 5_000}


async def test_a_large_json_answer_is_gzipped_when_accepted() -> None:
    app = build_probe_app(extra=(router,)).app
    async with client_of(app) as client:
        compressed = await client.get("/v1/compression/large", headers={"Accept-Encoding": "gzip"})
        plain = await client.get("/v1/compression/large", headers={"Accept-Encoding": "identity"})

    assert compressed.status_code == 200
    assert compressed.headers["content-encoding"] == "gzip"
    assert "accept-encoding" in compressed.headers["vary"].lower()
    assert plain.status_code == 200
    assert "content-encoding" not in plain.headers
    assert compressed.json() == plain.json()
