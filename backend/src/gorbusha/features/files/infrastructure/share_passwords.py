"""Share passwords: bcrypt hashes, the same way identity hashes sign-in passwords.

The adapter lives outside the domain because bcrypt is a third-party library; the domain
keeps only the token rules.
"""

from typing import Final

import bcrypt

PASSWORD_BYTES: Final = 72
PASSWORD_ROUNDS: Final = 12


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
