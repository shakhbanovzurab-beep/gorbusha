"""What a message may carry and when it stays editable (G4.1)."""

from datetime import UTC, datetime, timedelta

import pytest

from gorbusha.features.messaging.domain.messages import (
    MessageBodyError,
    MessageKind,
    content_of,
    editable,
)


def test_text_and_location_are_validated_by_kind() -> None:
    text = content_of(MessageKind.TEXT, {"text": "  Здравствуйте  "}, 0)
    location = content_of(MessageKind.LOCATION, {"lat": 55.75, "lon": 37.62, "accuracy": 15}, 0)

    assert (text.kind, text.body, text.preview) == (
        MessageKind.TEXT,
        {"text": "  Здравствуйте  "},
        "  Здравствуйте  ",
    )
    assert location.body == {"lat": 55.75, "lon": 37.62, "accuracy": 15}
    assert location.preview == "Геопозиция"


@pytest.mark.parametrize(
    ("kind", "body", "files"),
    [
        (MessageKind.TEXT, {"text": ""}, 0),
        (MessageKind.TEXT, {"text": "x" * 10_001}, 0),
        (MessageKind.TEXT, {"text": "x"}, 1),
        (MessageKind.LOCATION, {"lat": 91, "lon": 0}, 0),
        (MessageKind.LOCATION, {"lat": 0, "lon": 181}, 0),
        (MessageKind.IMAGE, {}, 0),
        (MessageKind.AUDIO, {"duration": 4}, 2),
        (MessageKind.VIDEO_NOTE, {"duration": 4}, 0),
        (MessageKind.DOCUMENT, {"caption": "x" * 1_001}, 1),
    ],
)
def test_malformed_content_is_refused(
    kind: MessageKind, body: dict[str, object], files: int
) -> None:
    with pytest.raises(MessageBodyError):
        content_of(kind, body, files)


def test_a_file_message_previews_its_caption_or_kind() -> None:
    captioned = content_of(MessageKind.IMAGE, {"caption": "Новая партия"}, 1)
    bare = content_of(MessageKind.VIDEO, {}, 1)

    assert captioned.body == {"caption": "Новая партия"}
    assert captioned.preview == "Новая партия"
    assert bare.preview == "Видео"


def test_only_an_own_text_is_editable_within_the_hour() -> None:
    now = datetime(2026, 11, 23, 12, tzinfo=UTC)

    assert editable("text", now - timedelta(minutes=59), None, now)
    assert not editable("text", now - timedelta(minutes=61), None, now)
    assert not editable("text", now - timedelta(minutes=1), now, now)
    assert not editable("image", now - timedelta(minutes=1), None, now)


def test_a_call_event_previews_its_media_and_outcome() -> None:
    missed = content_of(MessageKind.CALL, {"media": "video", "status": "missed", "duration": 0}, 0)
    ended = content_of(MessageKind.CALL, {"media": "audio", "status": "ended", "duration": 75}, 0)

    assert missed.preview == "Пропущенный видеозвонок"
    assert ended.preview == "Аудиозвонок"
    assert ended.body == {"media": "audio", "status": "ended", "duration": 75}
    with pytest.raises(MessageBodyError):
        content_of(MessageKind.CALL, {"media": "audio", "status": "missed"}, 1)
    with pytest.raises(MessageBodyError):
        content_of(MessageKind.CALL, {"media": "audio", "status": "ringing"}, 0)


def test_a_voice_message_keeps_its_waveform_and_refuses_a_bad_one() -> None:
    kept = content_of(MessageKind.AUDIO, {"duration": 7, "waveform": [0, 12, 31]}, 1)
    assert kept.body == {"duration": 7, "waveform": [0, 12, 31]}
    for bad in ([32], [-1], [], ["5"], [True], list(range(101))):
        with pytest.raises(MessageBodyError):
            content_of(MessageKind.AUDIO, {"duration": 7, "waveform": bad}, 1)
