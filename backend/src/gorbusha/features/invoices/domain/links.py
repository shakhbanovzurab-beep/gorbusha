"""Invoice links: an unguessable token, a three-day life and the PDF's storage key.

The token is shown once and only its SHA-256 stays on the server, so a leaked database row
opens nothing. The PDF is a snapshot of the document when the link was made.
"""

import hashlib
import secrets
from datetime import timedelta
from enum import StrEnum
from typing import Final
from uuid import UUID

LINK_LIFETIME: Final = timedelta(days=3)
TOKEN_BYTES: Final = 32
MAX_FILENAME: Final = 200


class InvoiceSubject(StrEnum):
    """What the invoice documents."""

    ORDER = "order"
    SALE = "sale"


def new_token() -> str:
    """A URL-safe token with enough entropy for a public link."""
    return secrets.token_urlsafe(TOKEN_BYTES)


def token_hash(token: str) -> str:
    """The one-way key stored in the database and used by the public lookup."""
    return hashlib.sha256(token.encode()).hexdigest()


def object_key(org_id: UUID, link_id: UUID) -> str:
    """Where the snapshot lives in the bucket, under the account's prefix."""
    return f"invoices/{org_id}/{link_id}.pdf"


def clean_filename(name: str) -> str:
    """The name the browser shows; never empty, never a path."""
    text = " ".join(name.replace("/", " ").replace("\\", " ").split())[:MAX_FILENAME]
    return text if text.lower().endswith(".pdf") else f"{text or 'Накладная'}.pdf"
