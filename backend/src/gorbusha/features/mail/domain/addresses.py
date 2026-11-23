"""A mailbox's address and password: derived from the account, never typed by its owner."""

import re
import secrets
from string import ascii_letters, digits
from typing import Final

LOCAL_MAX: Final = 40
LOCAL_PATTERN: Final = re.compile(r"^[a-z0-9][a-z0-9._-]{0,38}[a-z0-9]$")
# Имена, которые Timeweb или почтовые стандарты держат за собой.
RESERVED: Final = frozenset(
    {
        "abuse",
        "admin",
        "administrator",
        "hello",
        "hostmaster",
        "info",
        "mail",
        "noreply",
        "postmaster",
        "root",
        "security",
        "support",
        "webmaster",
    }
)
PASSWORD_ALPHABET: Final = ascii_letters + digits + "!@#%^&*"
PASSWORD_LENGTH: Final = 24


def local_part(slug: str) -> str:
    """The account's mailbox name from its slug, kept to the address' shape."""
    cleaned = re.sub(r"[^a-z0-9._-]+", "-", slug.lower()).strip("-._")
    cleaned = cleaned[:LOCAL_MAX].strip("-._")
    if not cleaned or cleaned in RESERVED:
        cleaned = f"account-{cleaned or 'mail'}"[:LOCAL_MAX].strip("-._")
    return cleaned or "account"


def address_for(domain: str, slug: str) -> str:
    """The full address on the configured domain."""
    return f"{local_part(slug)}@{domain}"


def new_password(length: int = PASSWORD_LENGTH) -> str:
    """A generated mailbox password with letters, digits and a symbol."""
    while True:
        candidate = "".join(secrets.choice(PASSWORD_ALPHABET) for _ in range(length))
        if (
            any(c.islower() for c in candidate)
            and any(c.isupper() for c in candidate)
            and any(c.isdigit() for c in candidate)
            and any(not c.isalnum() for c in candidate)
        ):
            return candidate
