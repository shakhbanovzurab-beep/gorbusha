"""Validation of a browser push subscription before it is stored or used.

Endpoints are URLs the server later POSTs to, so only the known browser push services
over HTTPS are accepted: this closes the server-side request forgery path of an arbitrary
endpoint. The keys are base64url P-256 material produced by the browser.
"""

import base64
import binascii
import hashlib
import re
from dataclasses import dataclass
from typing import Final
from urllib.parse import urlsplit

from gorbusha.features.notifications.domain.errors import NotificationRuleError

MAX_ENDPOINT_LENGTH: Final = 2048
MAX_DEVICE_NAME_LENGTH: Final = 80
P256DH_BYTES: Final = 65
AUTH_BYTES: Final = 16
ENDPOINT_SUFFIXES: Final = (
    "fcm.googleapis.com",
    "updates.push.services.mozilla.com",
    "push.services.mozilla.com",
    "web.push.apple.com",
    ".push.apple.com",
    "notify.windows.com",
)
CONTROL: Final = re.compile(r"[\x00-\x1f\x7f]")


@dataclass(frozen=True, slots=True)
class PushSubscriptionDraft:
    """A subscription as the browser sent it."""

    endpoint: str
    p256dh: str
    auth: str
    device_name: str = ""

    @property
    def checked(self) -> PushSubscriptionDraft:
        """The normalized draft; rule failures carry a stable code."""
        endpoint = validate_endpoint(self.endpoint)
        p256dh, auth = validate_keys(self.p256dh, self.auth)
        name = validate_device_name(self.device_name)
        return PushSubscriptionDraft(endpoint, p256dh, auth, name)

    @property
    def endpoint_hash(self) -> str:
        """A stable digest of the endpoint, used for ownership and deduplication."""
        return endpoint_hash(self.endpoint)

    @property
    def endpoint_host(self) -> str:
        """The host of the validated endpoint."""
        return str(urlsplit(self.endpoint).hostname or "").lower()


def validate_endpoint(endpoint: str) -> str:
    """An HTTPS endpoint of a known browser push service, without credentials or a fragment."""
    text = endpoint.strip()
    if not text or len(text) > MAX_ENDPOINT_LENGTH or CONTROL.search(text):
        raise NotificationRuleError("push_endpoint_invalid")
    parts = urlsplit(text)
    if (
        parts.scheme != "https"
        or not parts.hostname
        or parts.username is not None
        or parts.password is not None
        or parts.fragment
    ):
        raise NotificationRuleError("push_endpoint_invalid")
    host = parts.hostname.lower()
    if host != host.rstrip(".") or not _known_host(host):
        raise NotificationRuleError("push_endpoint_invalid")
    return text


def _known_host(host: str) -> bool:
    return any(
        host == suffix
        or (suffix.startswith(".") and host.endswith(suffix))
        or (not suffix.startswith(".") and host.endswith("." + suffix))
        for suffix in ENDPOINT_SUFFIXES
    )


def validate_keys(p256dh: str, auth: str) -> tuple[str, str]:
    """The two browser keys; P-256 uncompressed point and 16-byte auth secret."""
    point = _decode_key(p256dh, P256DH_BYTES)
    _decode_key(auth, AUTH_BYTES)
    if point[0] != 4:
        raise NotificationRuleError("push_keys_invalid")
    return p256dh.strip(), auth.strip()


def _decode_key(text: str, length: int) -> bytes:
    value = text.strip()
    if not value or len(value) > 256:
        raise NotificationRuleError("push_keys_invalid")
    padded = value + "=" * (-len(value) % 4)
    try:
        raw = base64.b64decode(padded, altchars=b"-_", validate=True)
    except binascii.Error, ValueError:
        raise NotificationRuleError("push_keys_invalid") from None
    if len(raw) != length:
        raise NotificationRuleError("push_keys_invalid")
    return raw


def validate_device_name(name: str | None) -> str:
    """A short human label for the device; names with control characters are refused."""
    value = (name or "").strip()
    if len(value) > MAX_DEVICE_NAME_LENGTH or CONTROL.search(value):
        raise NotificationRuleError("push_device_name_invalid")
    return value


def endpoint_hash(endpoint: str) -> str:
    """The SHA-256 hex digest of a raw endpoint string."""
    return hashlib.sha256(endpoint.encode("utf-8")).hexdigest()
