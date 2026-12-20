"""Push notification settings (`NOTIFICATIONS_*`), documented in `.env.example` section 2.

The VAPID key pair authenticates this server to browser push services. The private key
lives only in the process environment; the public key is read by the browser. A gated
environment refuses to start with push enabled and no valid pair.
"""

import base64
import binascii
from collections.abc import Iterator
from typing import Annotated, Final, Self
from urllib.parse import urlsplit

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from pydantic import AfterValidator, SecretStr, model_validator

from gorbusha.core.config.gate import GateViolation
from gorbusha.core.config.loading import Settings
from gorbusha.core.config.sections import SettingsSection

PUSH_TTL_SECONDS: Final = 86_400
P256_PUBLIC_BYTES: Final = 65
P256_PRIVATE_BYTES: Final = 32
VAPID_SUBJECT_MAX: Final = 256


def decode_vapid_key(value: str, length: int) -> bytes:
    """Decode a base64url VAPID key of the expected raw length."""
    if not value or len(value) > 512:
        raise ValueError("ключ VAPID — base64url без пробелов")
    padded = value + "=" * (-len(value) % 4)
    try:
        raw = base64.b64decode(padded, altchars=b"-_", validate=True)
    except binascii.Error, ValueError:
        raise ValueError("ключ VAPID — base64url без пробелов") from None
    if len(raw) != length:
        raise ValueError(f"ключ VAPID — {length} байт в base64url")
    return raw


def _check_public(value: str | None) -> str | None:
    if value is None:
        return None
    raw = decode_vapid_key(value, P256_PUBLIC_BYTES)
    try:
        ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), raw)
    except ValueError:
        raise ValueError("публичный ключ VAPID не точка P-256") from None
    return value.strip()


def _check_private(value: SecretStr | None) -> SecretStr | None:
    if value is None:
        return None
    text = value.get_secret_value().strip()
    raw = decode_vapid_key(text, P256_PRIVATE_BYTES)
    try:
        _private_key(raw)
    except ValueError:
        raise ValueError("приватный ключ VAPID вне порядка P-256") from None
    return SecretStr(text)


def _private_key(raw: bytes) -> ec.EllipticCurvePrivateKey:
    number = int.from_bytes(raw, "big")
    if number <= 0:
        raise ValueError("zero key")
    return ec.derive_private_key(number, ec.SECP256R1())


def _check_subject(value: str) -> str:
    text = value.strip()
    parts = urlsplit(text)
    valid = (
        0 < len(text) <= VAPID_SUBJECT_MAX
        and not any(ch.isspace() or ord(ch) < 32 for ch in text)
        and (
            (parts.scheme == "mailto" and "@" in parts.path)
            or (parts.scheme == "https" and bool(parts.hostname))
        )
    )
    if not valid:
        raise ValueError("VAPID subject — mailto:адрес или https://адрес")
    return text


PublicKey = Annotated[str | None, AfterValidator(_check_public)]
PrivateKey = Annotated[SecretStr | None, AfterValidator(_check_private)]
Subject = Annotated[str, AfterValidator(_check_subject)]


class NotificationsSettings(SettingsSection):
    """Browser push notifications: the VAPID key pair and the sender identity."""

    notifications_push_enabled: bool = True
    notifications_vapid_public_key: PublicKey = None
    notifications_vapid_private_key: PrivateKey = None
    notifications_vapid_subject: Subject = "mailto:support@gorbusha.tech"

    @model_validator(mode="after")
    def keys_whole(self) -> Self:
        """The public and private keys come together and belong to one P-256 pair."""
        public = self.notifications_vapid_public_key
        private = self.notifications_vapid_private_key
        if (public is None) != (private is None):
            raise ValueError(
                "NOTIFICATIONS_VAPID_PUBLIC_KEY и NOTIFICATIONS_VAPID_PRIVATE_KEY: "
                "нужны оба ключа VAPID"
            )
        if public is not None and private is not None:
            raw_private = decode_vapid_key(private.get_secret_value(), P256_PRIVATE_BYTES)
            derived = (
                _private_key(raw_private)
                .public_key()
                .public_bytes(
                    serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
                )
            )
            expected = decode_vapid_key(public, P256_PUBLIC_BYTES)
            if derived != expected:
                raise ValueError("публичный и приватный ключи VAPID не совпадают")
        return self

    @property
    def configured(self) -> bool:
        """Both keys and the enabled switch are present."""
        return (
            self.notifications_push_enabled
            and self.notifications_vapid_public_key is not None
            and self.notifications_vapid_private_key is not None
        )

    @property
    def vapid_public_key(self) -> str | None:
        """The public key when push is usable, else None."""
        if not self.configured:
            return None
        return self.notifications_vapid_public_key

    @property
    def vapid_private_key(self) -> str | None:
        """The raw base64url private key when push is usable, else None."""
        if not self.configured or self.notifications_vapid_private_key is None:
            return None
        return self.notifications_vapid_private_key.get_secret_value().strip()

    @property
    def vapid_subject(self) -> str:
        """The VAPID subject claim."""
        return self.notifications_vapid_subject


def notifications_vapid_configured(settings: Settings) -> Iterator[GateViolation]:
    """Outside development push needs its VAPID pair; the keys are never optional there."""
    section = settings.features.get(NotificationsSettings)
    if not section.notifications_push_enabled:
        return
    if section.notifications_vapid_public_key is None:
        yield GateViolation(
            "NOTIFICATIONS_VAPID_PUBLIC_KEY",
            "без ключей VAPID push-уведомления не работают",
        )
    if section.notifications_vapid_private_key is None:
        yield GateViolation(
            "NOTIFICATIONS_VAPID_PRIVATE_KEY",
            "без ключей VAPID push-уведомления не работают",
        )
