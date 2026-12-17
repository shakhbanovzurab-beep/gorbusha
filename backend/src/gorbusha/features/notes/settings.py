"""The notes slice's settings (`NOTES_*`) and their production check (plan step 6, SM-5).

The findings, the write-up and the transcript cleanup use studio's platform route of Leo's
`leo` role — the model installed for Leo on Admin > AI models. `NOTES_MODEL` and
`NOTES_ENHANCE_MODEL` stand in only where studio is not bound. Recordings are transcribed
with their speakers by `NOTES_TRANSCRIBE_MODEL` (ADR 0073), each with an optional fallback.
Outside development `NOTES_MODEL` is still required by the gate. `ffprobe` and `ffmpeg`
calls are bounded by `NOTES_MEDIA_SECONDS` and `NOTES_MEDIA_MEMORY_MB` (MT-D10).
"""

from collections.abc import Iterator

from pydantic import PositiveInt

from gorbusha.core.config.gate import GateViolation
from gorbusha.core.config.loading import Settings
from gorbusha.core.config.sections import SettingsSection


class NotesSettings(SettingsSection):
    """Which model writes the notes of meetings."""

    # Запасная модель вне studio, где модель Leo не привязана; в остальных случаях —
    # платформенный маршрут роли `leo`.
    notes_model: str | None = None
    # Запасная модель: ей переходит вызов, когда основная недоступна.
    notes_fallback_model: str | None = None
    # Модель OpenRouter, которая расшифровывает записи с таймстемпами и говорящими,
    # например elevenlabs/scribe-v2 (ADR 0073).
    notes_transcribe_model: str | None = None
    # Запасная модель расшифровки; если она не размечает говорящих, строки будут без них.
    notes_transcribe_fallback_model: str | None = None
    # Запасная модель чистки расшифровки вне studio; иначе используется модель Leo.
    notes_enhance_model: str = "deepseek/deepseek-v4-flash"
    notes_enhance_fallback_model: str | None = None
    # Пределы одного вызова ffprobe или ffmpeg (MT-D10): секунды и мегабайты адресного пространства.
    notes_media_seconds: PositiveInt = 300
    notes_media_memory_mb: PositiveInt = 1024


def notes_model_set(settings: Settings) -> Iterator[GateViolation]:
    """Outside development a meeting's notes and recordings have their models."""
    meetings = settings.features.get(NotesSettings)
    if not meetings.notes_model:
        yield GateViolation(
            "NOTES_MODEL", "без модели заметок встречи остаются без записи и находок"
        )
    if not meetings.notes_transcribe_model:
        yield GateViolation(
            "NOTES_TRANSCRIBE_MODEL", "без модели расшифровки записи встреч не расшифровываются"
        )
