"""Messaging's own settings: the model that turns voice messages and video notes into text."""

from pydantic import Field

from gorbusha.core.config.sections import SettingsSection


class MessagingSettings(SettingsSection):
    """The speech model of the messenger's «→A» button, as the AI provider names it."""

    # Модель OpenRouter для расшифровки голосовых и видеосообщений (выбор владельца, 2026-12-14).
    messaging_transcribe_model: str = Field(
        default="openai/whisper-large-v3-turbo", min_length=1, max_length=128
    )
