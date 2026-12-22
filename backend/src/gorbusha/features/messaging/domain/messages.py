"""What a message may carry and how long it stays editable (G4.1).

Text is limited to 10 000 characters; a photo, a video, a file, a voice message and a
video note arrive as files the files slice holds, and a location is a pair of coordinates.
An author edits the text of their own message for one hour; everything else is immutable
an account deletes its own message for both sides, and any message for itself (ADR 0113).
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Final


class ConversationKind(StrEnum):
    """A conversation is a store's and a supplier's, or a support thread."""

    DIRECT = "direct"
    SUPPORT = "support"


class MessageKind(StrEnum):
    TEXT = "text"
    IMAGE = "image"
    VIDEO = "video"
    DOCUMENT = "document"
    AUDIO = "audio"
    VIDEO_NOTE = "video_note"
    LOCATION = "location"
    CALL = "call"


TEXT_MAX: Final = 10_000
CAPTION_MAX: Final = 1_000
EDIT_WINDOW: Final = timedelta(hours=1)
# Форма волны голосового: столбики 0..31, как их рисует пузырь; больше 100 — не форма, а данные.
WAVEFORM_BARS: Final = 100
WAVEFORM_TOP: Final = 31
SINGLE_FILE: Final = frozenset({MessageKind.AUDIO, MessageKind.VIDEO_NOTE})


class MessageBodyError(ValueError):
    """The body does not match its kind; the route answers 422 `message_body_invalid`."""


@dataclass(frozen=True, slots=True)
class MessageContent:
    """A validated message body and the number of files it needs."""

    kind: MessageKind
    body: dict[str, object]
    files: int

    @property
    def preview(self) -> str:
        """The one line the conversation list shows."""
        if self.kind is MessageKind.TEXT:
            return str(self.body["text"])[:200]
        if self.kind is MessageKind.LOCATION:
            return "Геопозиция"
        if self.kind is MessageKind.CALL:
            media = "видеозвонок" if self.body.get("media") == "video" else "аудиозвонок"
            status = self.body.get("status")
            if status == "missed":
                return f"Пропущенный {media}"
            if status == "declined":
                return "Звонок отклонён"
            return media.capitalize()
        caption = str(self.body.get("caption") or "")
        return caption[:200] or LABELS[self.kind]


LABELS: Final = {
    MessageKind.IMAGE: "Фото",
    MessageKind.VIDEO: "Видео",
    MessageKind.DOCUMENT: "Документ",
    MessageKind.AUDIO: "Голосовое сообщение",
    MessageKind.VIDEO_NOTE: "Видеосообщение",
    MessageKind.LOCATION: "Геопозиция",
    MessageKind.CALL: "Звонок",
}


def content_of(kind: MessageKind, body: dict[str, object], files: int) -> MessageContent:
    """The body for its kind; malformed content is refused before anything is written."""
    if kind is MessageKind.TEXT:
        return _text_body(body, files)
    if kind is MessageKind.LOCATION:
        return _location_body(body, files)
    if kind is MessageKind.CALL:
        return _call_body(body, files)
    return _media_body(kind, body, files)


def _text_body(body: dict[str, object], files: int) -> MessageContent:
    text = body.get("text")
    if not isinstance(text, str) or not text.strip() or len(text) > TEXT_MAX or files:
        raise MessageBodyError
    return MessageContent(MessageKind.TEXT, {"text": text}, 0)


def _location_body(body: dict[str, object], files: int) -> MessageContent:
    lat, lon, accuracy = body.get("lat"), body.get("lon"), body.get("accuracy")
    if not _coordinate(lat, lon) or files:
        raise MessageBodyError
    kept: dict[str, object] = {"lat": lat, "lon": lon}
    if accuracy is not None:
        if isinstance(accuracy, bool) or not isinstance(accuracy, (int, float)):
            raise MessageBodyError
        if not 0 <= accuracy <= 100_000:
            raise MessageBodyError
        kept["accuracy"] = accuracy
    return MessageContent(MessageKind.LOCATION, kept, 0)


def _call_body(body: dict[str, object], files: int) -> MessageContent:
    media = body.get("media")
    status = body.get("status")
    duration = body.get("duration", 0)
    if media not in {"audio", "video"} or status not in {"ended", "missed", "declined"} or files:
        raise MessageBodyError
    if (
        isinstance(duration, bool)
        or not isinstance(duration, (int, float))
        or not 0 <= duration <= 86_400
    ):
        raise MessageBodyError
    return MessageContent(
        MessageKind.CALL,
        {"media": media, "status": status, "duration": int(duration)},
        0,
    )


def _media_body(kind: MessageKind, body: dict[str, object], files: int) -> MessageContent:
    caption = body.get("caption")
    if caption is not None and (not isinstance(caption, str) or len(caption) > CAPTION_MAX):
        raise MessageBodyError
    if kind in SINGLE_FILE and files != 1:
        raise MessageBodyError
    if not 1 <= files <= 10:
        raise MessageBodyError
    kept: dict[str, object] = {} if not caption else {"caption": caption}
    if kind in {MessageKind.AUDIO, MessageKind.VIDEO_NOTE}:
        duration = body.get("duration")
        if isinstance(duration, bool) or not isinstance(duration, (int, float)):
            raise MessageBodyError
        if not 0 <= duration <= 300:
            raise MessageBodyError
        kept["duration"] = duration
    if kind is MessageKind.AUDIO and body.get("waveform") is not None:
        kept["waveform"] = _waveform(body["waveform"])
    return MessageContent(kind, kept, files)


def _waveform(value: object) -> list[int]:
    """The voice message's bars, each 0..31; anything else is refused."""
    if not isinstance(value, list) or not 0 < len(value) <= WAVEFORM_BARS:
        raise MessageBodyError
    bars: list[int] = []
    for bar in value:
        if isinstance(bar, bool) or not isinstance(bar, int) or not 0 <= bar <= WAVEFORM_TOP:
            raise MessageBodyError
        bars.append(bar)
    return bars


def _coordinate(lat: object, lon: object) -> bool:
    if isinstance(lat, bool) or isinstance(lon, bool):
        return False
    return (
        isinstance(lat, (int, float))
        and isinstance(lon, (int, float))
        and -90 <= lat <= 90
        and -180 <= lon <= 180
    )


def editable(kind: str, created_at: datetime, deleted_at: datetime | None, now: datetime) -> bool:
    """Only the author's own text stays editable for an hour after it was sent."""
    return kind == MessageKind.TEXT.value and deleted_at is None and now - created_at <= EDIT_WINDOW
