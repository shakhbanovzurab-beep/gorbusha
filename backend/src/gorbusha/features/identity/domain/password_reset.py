"""Reset links: one use, 60 minutes, a new one voids the older ones (draft spec 001, ADR 0045).

The link carries a random secret after a fixed `eu_` prefix: the prefix once named the
account's home, and links already mailed keep working (ADR 0094).
Only SHA-256 of the secret is stored, so a copy of the table opens no account.
"""

import hashlib
import secrets
from dataclasses import dataclass
from datetime import timedelta
from typing import Final

RESET_LIFETIME: Final = timedelta(minutes=60)
SECRET_BYTES: Final = 32
SEPARATOR: Final = "_"
PREFIX: Final = "eu"


@dataclass(frozen=True, slots=True)
class ResetToken:
    """The secret of a reset link."""

    secret: str

    @property
    def text(self) -> str:
        """The token as the link carries it: `eu_<secret>`."""
        return f"{PREFIX}{SEPARATOR}{self.secret}"

    @property
    def digest(self) -> bytes:
        """SHA-256 of the secret, as the table stores it."""
        return hashlib.sha256(self.secret.encode("ascii")).digest()


def new_reset_token() -> ResetToken:
    """A new random reset token."""
    return ResetToken(secrets.token_urlsafe(SECRET_BYTES))


def parse_reset_token(text: str) -> ResetToken | None:
    """The token of a link, or None for text that is not one."""
    prefix, separator, secret = text.partition(SEPARATOR)
    if not separator or prefix != PREFIX or not secret or not secret.isascii():
        return None
    return ResetToken(secret)
