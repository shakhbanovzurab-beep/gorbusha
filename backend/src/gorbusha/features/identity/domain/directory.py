"""The directory key: the only trace of an email outside (§6, nfr-4, inv-2)."""

import hashlib
import hmac
from enum import StrEnum
from typing import Final

from gorbusha.features.identity.domain.emails import NormalizedEmail

DIRECTORY_KEY_MIN_BYTES: Final = 32


def email_hmac(key: bytes, email: NormalizedEmail) -> bytes:
    """HMAC-SHA256 of the normalised address under the directory key (32 bytes)."""
    return hmac.new(key, email.value.encode("utf-8"), hashlib.sha256).digest()


class DirectoryState(StrEnum):
    """The state of an address in the directory (§6)."""

    # Адрес занят аккаунтом, который ещё пишется.
    CLAIMED = "claimed"
    ACTIVE = "active"
    FROZEN = "frozen"
    BANNED = "banned"
    DELETION_SCHEDULED = "deletion_scheduled"
    DELETED = "deleted"


# Строки каталога, за которыми нет аккаунта: он ещё не записан или уже стёрт.
NOT_ACCOUNTS: Final = frozenset({DirectoryState.CLAIMED, DirectoryState.DELETED})
