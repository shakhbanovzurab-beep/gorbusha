"""Share links: unguessable tokens and optional passwords for a file.

The token is returned once and only its SHA-256 stays on the server; a password is hashed
with bcrypt, the same way identity hashes sign-in passwords. A share never outlives the
file it points at: the public lookup ignores deleted and hidden files.
"""

import hashlib
import secrets
from typing import Final

import bcrypt

PASSWORD_BYTES: Final = 72
PASSWORD_ROUNDS: Final = 12


def new_token() -> str:
    """A URL-safe token with enough entropy for a public link."""
    return secrets.token_urlsafe(32)


def token_hash(token: str) -> str:
    """The one-way key stored in the database and used by the public lookup."""
    return hashlib.sha256(token.encode()).hexdigest()


def hash_password(password: str) -> str:
    """A bcrypt hash of the share password."""
    return bcrypt.hashpw(
        password.encode()[:PASSWORD_BYTES], bcrypt.gensalt(PASSWORD_ROUNDS)
    ).decode()


def password_matches(password: str, stored: str) -> bool:
    """Whether the password opens the share; a malformed stored hash never matches."""
    try:
        return bcrypt.checkpw(password.encode()[:PASSWORD_BYTES], stored.encode("ascii"))
    except ValueError, UnicodeEncodeError:
        return False
