"""The multipart bodies the support routes document (G7.2-G7.3).

The routes parse the form themselves: a Pydantic form model would name the body schema
after the route and put `__` into the OpenAPI document. The schema below is the same shape,
with a stable name.
"""

from typing import Any, Final

FILE: Final[dict[str, Any]] = {"type": "array", "items": {"type": "string", "format": "binary"}}
CATEGORY: Final[dict[str, Any]] = {
    "type": "string",
    "enum": ["billing", "bug", "account", "feature", "other"],
}


def ticket_body() -> dict[str, Any]:
    """`POST /v1/support/tickets`."""
    return _multipart(
        required=("subject", "category", "body"),
        properties={
            "subject": {"type": "string", "maxLength": 120},
            "category": CATEGORY,
            "body": {"type": "string", "maxLength": 5000},
            "files": FILE,
        },
        name="SupportTicketForm",
    )


def reply_body() -> dict[str, Any]:
    """`POST /v1/support/tickets/{id}/messages`."""
    return _multipart(
        required=("body",),
        properties={
            "body": {"type": "string", "maxLength": 5000},
            "files": FILE,
        },
        name="SupportReplyForm",
    )


def operator_body() -> dict[str, Any]:
    """`POST /v1/admin/support/conversations/{id}/messages`."""
    return _multipart(
        required=("body",),
        properties={
            "body": {"type": "string", "maxLength": 5000},
            "internal": {"type": "boolean", "default": False},
            "files": FILE,
        },
        name="SupportOperatorMessageForm",
    )


def _multipart(
    *, required: tuple[str, ...], properties: dict[str, Any], name: str
) -> dict[str, Any]:
    return {
        "requestBody": {
            "required": True,
            "content": {
                "multipart/form-data": {
                    "schema": {
                        "title": name,
                        "type": "object",
                        "required": list(required),
                        "properties": properties,
                    }
                }
            },
        }
    }
