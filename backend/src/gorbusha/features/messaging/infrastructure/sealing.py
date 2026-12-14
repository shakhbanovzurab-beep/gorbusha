"""Message bodies and previews encrypted at rest under the platform's Fernet ring (ADR 0099).

A sealed message keeps `{}` in `messages.body` and the whole body, encrypted, in
`messages.sealed_body`; a sealed conversation preview keeps `''` in `last_message_text` and
the text in `last_message_sealed`. Reading accepts both forms, so rows written before the
change and rows written while sealing is switched off stay readable; the `seal_bodies` tick
moves every row to the configured form.
"""

import json
from dataclasses import dataclass
from typing import Any, Final

import structlog

from gorbusha.core.crypto.key_ring import FernetKeyRing, UndecryptableCiphertextError

log = structlog.stdlib.get_logger(__name__)
EMPTY_BODY: Final[dict[str, object]] = {}


@dataclass(frozen=True, slots=True)
class SealedBody:
    """What a message row stores: the plain body or `{}`, and the ciphertext or None."""

    body: dict[str, object]
    sealed: bytes | None


@dataclass(frozen=True, slots=True)
class SealedText:
    """What a conversation row stores for its preview."""

    text: str
    sealed: bytes | None


class BodySeal:
    """Seals new bodies when a key and the switch allow it; opens bodies of either form."""

    def __init__(self, ring: FernetKeyRing | None, *, enabled: bool) -> None:
        self._ring = ring
        self._enabled = enabled

    @property
    def sealing(self) -> bool:
        """Whether new writes are encrypted."""
        return self._enabled and self._ring is not None

    @property
    def ring(self) -> FernetKeyRing | None:
        """The key ring, for the tick that rotates stored ciphertexts."""
        return self._ring

    def seal_body(self, body: dict[str, object]) -> SealedBody:
        """The stored form of a message body."""
        if self._ring is None or not self._enabled:
            return SealedBody(dict(body), None)
        plain = json.dumps(body, ensure_ascii=False, separators=(",", ":"))
        return SealedBody(dict(EMPTY_BODY), self._ring.encrypt(plain))

    def open_body(self, body: dict[str, Any], sealed: bytes | None) -> dict[str, Any]:
        """The message body, whichever form the row has; an unreadable one is logged and empty."""
        opened = self.try_open_body(body, sealed)
        return {} if opened is None else opened

    def try_open_body(self, body: dict[str, Any], sealed: bytes | None) -> dict[str, Any] | None:
        """The message body, or None when its ciphertext cannot be opened."""
        if sealed is None:
            return dict(body)
        opened = self._open(sealed)
        if opened is None:
            return None
        value = json.loads(opened)
        return value if isinstance(value, dict) else None

    def seal_text(self, text: str) -> SealedText:
        """The stored form of a conversation preview."""
        if self._ring is None or not self._enabled or not text:
            return SealedText(text, None)
        return SealedText("", self._ring.encrypt(text))

    def open_text(self, text: str, sealed: bytes | None) -> str:
        """The conversation preview, whichever form the row has."""
        if sealed is None:
            return text
        return self._open(sealed) or ""

    def _open(self, sealed: bytes) -> str | None:
        if self._ring is None:
            log.error("Зашифрованное сообщение не открыть: FERNET_KEY не задан")
            return None
        try:
            return self._ring.decrypt(sealed)
        except UndecryptableCiphertextError:
            log.error("Зашифрованное сообщение не расшифровывается ни одним ключом кольца")
            return None
