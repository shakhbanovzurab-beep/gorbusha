"""Inline PDF responses for browser tabs."""

from urllib.parse import quote

from fastapi import Response


def pdf_response(data: bytes, filename: str) -> Response:
    """Return a PDF that a new browser tab opens instead of downloading."""
    encoded = quote(filename)
    return Response(
        content=data,
        media_type="application/pdf",
        headers={
            "Content-Disposition": (
                f"inline; filename=\"document.pdf\"; filename*=UTF-8''{encoded}"
            ),
            "Cache-Control": "private, no-store",
        },
    )
