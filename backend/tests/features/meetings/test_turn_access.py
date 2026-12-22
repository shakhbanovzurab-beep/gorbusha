"""The relay access minted for the messenger's calls (ADR 0112)."""

import re
import uuid
from pathlib import Path
from typing import Final

from pydantic import SecretStr

from gorbusha.features.meetings.infrastructure.turn_access import LiveKitRelay
from gorbusha.features.meetings.settings import LiveKitSettings

ROOT: Final = Path(__file__).parents[4]
# Схема учётных данных — внутренность LiveKit. Эту пару для этого ключа принял образ v1.13.11
# (Allocate Success). Обновляете образ — сначала выделите адрес с новой парой на нём.
CHECKED_IMAGE: Final = "livekit/livekit-server:v1.13.11"
USERNAME: Final = "wAjNzADMwADOxwXYjJTNmRmMygjNyQTZhJmNtwGbhNGfKTs3kDukgKI"
CREDENTIAL: Final = "VPlbkRaURErBh1fAWfF7uFlAseUCch5yVEV8T7IpSyOB"
PERSON: Final = uuid.UUID(int=7)


def relay(host: str | None = "turn.local") -> LiveKitRelay:
    settings = LiveKitSettings(
        livekit_turn_host=host,
        livekit_api_key="APIprobe",
        livekit_api_secret=SecretStr("0123456789abcdef0123456789abcdef-probe"),
    )
    return LiveKitRelay(settings, lambda: 1_800_000_000.0)


def test_the_pair_is_the_one_livekit_accepted() -> None:
    access = relay().issue(PERSON)
    assert access is not None
    assert (access.username, access.credential) == (USERNAME, CREDENTIAL)
    assert access.stun_urls == ("stun:turn.local:3478",)
    assert access.turn_urls == (
        "turn:turn.local:3478?transport=udp",
        "turns:turn.local:443?transport=tcp",
    )
    assert access.expires_in == 3600


def test_no_public_name_means_no_relay() -> None:
    assert relay(None).issue(PERSON) is None


def test_the_scheme_was_checked_against_the_deployed_image() -> None:
    images = {
        found
        for path in ("compose.dev.yaml", "deploy/staging/compose.yaml")
        for found in re.findall(
            r"livekit/livekit-server:v[\d.]+", (ROOT / path).read_text(encoding="utf-8")
        )
    }
    assert images == {CHECKED_IMAGE}
