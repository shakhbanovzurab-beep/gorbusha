"""Webhook secrets and the Fernet ring (G5.5)."""

import secrets
from http import HTTPStatus
from typing import Final

from gorbusha.core.crypto.key_ring import (
    FernetKeyRing,
    UndecryptableCiphertextError,
)
from gorbusha.core.kernel.errors import AppError

SECRET_BYTES: Final = 32


class SecretBox:
    """Encrypts a webhook secret; the key ring is optional in a local process."""

    def __init__(self, ring: FernetKeyRing | None) -> None:
        self._ring = ring

    def new(self) -> tuple[str, bytes, str]:
        """A fresh `whsec_…`, its ciphertext and the prefix the screen shows."""
        secret = f"whsec_{secrets.token_urlsafe(SECRET_BYTES)}"
        return secret, self.encrypt(secret), f"{secret[:12]}…"

    def encrypt(self, secret: str) -> bytes:
        if self._ring is None:
            raise AppError("encryption_unavailable", HTTPStatus.SERVICE_UNAVAILABLE)
        return self._ring.encrypt(secret)

    def decrypt(self, ciphertext: bytes) -> str:
        if self._ring is None:
            raise AppError("encryption_unavailable", HTTPStatus.SERVICE_UNAVAILABLE)
        try:
            return self._ring.decrypt(ciphertext)
        except UndecryptableCiphertextError as error:
            raise AppError("webhook_secret_unreadable", HTTPStatus.SERVICE_UNAVAILABLE) from error
