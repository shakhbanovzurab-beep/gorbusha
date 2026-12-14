"""A message's recording in a form the speech model takes (ADR 0099).

A voice message in a format the provider knows goes as it is. Anything else, a video note
above all, has its sound taken out by `ffmpeg`: mono Opus at 32 kbit/s, enough for speech
and a fraction of the video's bytes. The tool runs with a deadline and is killed with its
children when it overruns.
"""

import asyncio
import contextlib
import os
import signal
import tempfile
from http import HTTPStatus
from pathlib import Path
from typing import Final

import structlog

from gorbusha.core.kernel.errors import AppError

# Форматы, которые провайдер речи принимает как есть (core/ai/adapters/audio_formats.py).
AS_IS: Final = frozenset(
    {"audio/webm", "audio/mp4", "audio/x-m4a", "audio/ogg", "audio/mpeg", "audio/wav"}
)
FFMPEG_SECONDS: Final = 30
SPEECH_TYPE: Final = "audio/ogg"
log = structlog.stdlib.get_logger(__name__)


def unreadable() -> AppError:
    """The recording has no sound the model can hear."""
    return AppError("transcript_unreadable", HTTPStatus.UNPROCESSABLE_ENTITY)


async def speech_audio(data: bytes, content_type: str) -> tuple[bytes, str]:
    """The bytes and the media type to send for transcription."""
    base = content_type.split(";", maxsplit=1)[0].strip().lower()
    if base in AS_IS:
        return data, base
    with tempfile.TemporaryDirectory(prefix="gorbusha-speech-") as folder:
        source, target = Path(folder) / "source", Path(folder) / "speech.ogg"
        await asyncio.to_thread(source.write_bytes, data)
        await _ffmpeg([
            "ffmpeg", "-nostdin", "-hide_banner", "-v", "error", "-y",
            "-protocol_whitelist", "file", "-i", str(source),
            "-vn", "-ac", "1", "-c:a", "libopus", "-b:a", "32k", str(target),
        ])  # fmt: skip
        speech = await asyncio.to_thread(target.read_bytes)
    if not speech:
        raise unreadable()
    return speech, SPEECH_TYPE


async def _ffmpeg(command: list[str]) -> None:
    process = await asyncio.create_subprocess_exec(
        *command,
        stdin=asyncio.subprocess.DEVNULL,
        stdout=asyncio.subprocess.DEVNULL,
        stderr=asyncio.subprocess.PIPE,
        env={"PATH": "/usr/local/bin:/usr/bin:/bin"},
        # Своя группа процессов: по сроку убивается ffmpeg вместе с потомками.
        start_new_session=True,
    )
    try:
        _, err = await asyncio.wait_for(process.communicate(), timeout=FFMPEG_SECONDS)
    except TimeoutError:
        with contextlib.suppress(ProcessLookupError):
            os.killpg(process.pid, signal.SIGKILL)
        await process.communicate()
        log.warning("ffmpeg не уложился во время при извлечении звука сообщения")
        raise unreadable() from None
    if process.returncode != 0:
        log.warning(
            "ffmpeg не извлёк звук сообщения",
            code=process.returncode,
            detail=err.decode(errors="replace")[:200],
        )
        raise unreadable()
