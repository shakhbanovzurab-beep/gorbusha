"""Short-lived credentials of LiveKit's embedded TURN (ADR 0112).

LiveKit issues them to its own participants and has no API that issues them to anyone else,
but the scheme is a pure function of the API key and secret (`pkg/service/turn.go`): the user
name is `base62("{key}|{participant}|{expires}")` and the password is
`base62(sha256("{secret}|{participant}|{expires}"))`. The scheme is LiveKit's internal
detail, so it is tied to the pinned image: `test_turn_access.py` keeps a pair that v1.13.11
accepted and fails when the image changes, until the scheme is checked against the new one.
"""

import hashlib
import time
from collections.abc import Callable
from typing import Final
from uuid import UUID

from gorbusha.features.meetings.contracts.relay_servers import RelayAccess
from gorbusha.features.meetings.settings import LiveKitSettings

ALPHABET: Final = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789"
# Срок проверяется только при выделении адреса: идущий звонок им не ограничен.
LIFETIME_SECONDS: Final = 3600
TURN_UDP_PORT: Final = 3478
TURN_TLS_PORT: Final = 443


def base62(data: bytes) -> str:
    """The variable-length base62 of LiveKit's Go library: six bits a character, or five."""
    value, left, out = int.from_bytes(data), len(data) * 8, []
    while left > 0:
        if left <= 6:
            out.append(ALPHABET[value])
            break
        # Группы 30 и 31 (61 и 62 с шестым битом) не влезают в алфавит и идут пятью битами.
        size = 5 if value & 0x1E == 0x1E else 6
        out.append(ALPHABET[value & ((1 << size) - 1)])
        value, left = value >> size, left - size
    return "".join(out)


class LiveKitRelay:
    """The `meetings.relay_servers` binding over the platform's LiveKit."""

    def __init__(self, settings: LiveKitSettings, clock: Callable[[], float] = time.time) -> None:
        self._settings = settings
        self._clock = clock

    def issue(self, user_id: UUID) -> RelayAccess | None:
        """Access that opens relay addresses for an hour; None when TURN has no public name."""
        settings = self._settings
        host, key, secret = (
            settings.livekit_turn_host,
            settings.livekit_api_key,
            settings.livekit_api_secret,
        )
        if host is None or key is None or secret is None:
            return None
        # Имя для LiveKit — отпечаток: человек по журналам ретранслятора не узнаётся.
        name = "call-" + hashlib.sha256(user_id.bytes).hexdigest()[:16]
        expires = int(self._clock()) + LIFETIME_SECONDS
        signed = f"{secret.get_secret_value()}|{name}|{expires}".encode()
        return RelayAccess(
            stun_urls=(f"stun:{host}:{TURN_UDP_PORT}",),
            turn_urls=(
                f"turn:{host}:{TURN_UDP_PORT}?transport=udp",
                f"turns:{host}:{TURN_TLS_PORT}?transport=tcp",
            ),
            username=base62(f"{key}|{name}|{expires}".encode()),
            credential=base62(hashlib.sha256(signed).digest()),
            expires_in=LIFETIME_SECONDS,
        )
