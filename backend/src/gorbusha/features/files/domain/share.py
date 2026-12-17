"""Share links: unguessable tokens for a file.

The token is returned once and only its SHA-256 stays on the server; an optional password is
hashed by the infrastructure adapter `share_passwords`. A share never outlives the file it
points at: the public lookup ignores deleted and hidden files.
"""

import hashlib
import secrets

MIN_SHARE_PASSWORD_LENGTH = 8


def new_token() -> str:
    """A URL-safe token with enough entropy for a public link."""
    return secrets.token_urlsafe(32)


def token_hash(token: str) -> str:
    """The one-way key stored in the database and used by the public lookup."""
    return hashlib.sha256(token.encode()).hexdigest()
