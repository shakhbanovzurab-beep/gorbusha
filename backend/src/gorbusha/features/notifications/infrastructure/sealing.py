"""Sealing of the browser subscription credentials kept in the database.

The endpoint is a capability URL and the auth secret is a shared secret; both are kept
encrypted with the platform's Fernet key ring. A process without the key cannot register
or send subscriptions, which the production gate refuses outside development.
"""

import json
from dataclasses import dataclass

from gorbusha.core.crypto.key_ring import FernetKeyRing
from gorbusha.features.notifications.domain.subscription import PushSubscriptionDraft


class PushSealerMissingError(Exception):
    """A subscription needs sealing, but the process has no Fernet key."""


@dataclass(frozen=True, slots=True)
class PushCredentials:
    """The decrypted values needed for one Web Push request."""

    endpoint: str
    p256dh: str
    auth: str


class PushSealer:
    """Seals and opens subscription credentials through the process key ring."""

    def __init__(self, ring: FernetKeyRing | None) -> None:
        self._ring = ring

    @property
    def ready(self) -> bool:
        """Whether a key ring is available."""
        return self._ring is not None

    def seal(self, draft: PushSubscriptionDraft) -> bytes:
        """The ciphertext of a validated draft."""
        if self._ring is None:
            raise PushSealerMissingError
        payload = json.dumps(
            {"endpoint": draft.endpoint, "p256dh": draft.p256dh, "auth": draft.auth},
            ensure_ascii=False,
            separators=(",", ":"),
        )
        return self._ring.encrypt(payload)

    def open(self, sealed: bytes) -> PushCredentials:
        """The credentials of a ciphertext; a key ring problem is explicit."""
        if self._ring is None:
            raise PushSealerMissingError
        try:
            data = json.loads(self._ring.decrypt(sealed))
            if not isinstance(data, dict):
                raise TypeError
        except (ValueError, TypeError, KeyError) as error:
            message = "секрет push-подписки повреждён"
            raise ValueError(message) from error
        return PushCredentials(
            endpoint=str(data["endpoint"]),
            p256dh=str(data["p256dh"]),
            auth=str(data["auth"]),
        )
