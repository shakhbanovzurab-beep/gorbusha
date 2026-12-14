"""Reading the fields of a messaging socket frame; a malformed one is `bad_frame` (G4.4)."""

from uuid import UUID

from gorbusha.core.web.sockets import GatewaySocket
from gorbusha.features.messaging.application.message_files import FromFile, FromUpload


def uuid_of(value: object) -> UUID:
    """A required identifier."""
    return UUID(str(value))


def optional_uuid(value: object) -> UUID | None:
    """An identifier that may be absent."""
    return None if value is None else uuid_of(value)


def optional_text(value: object) -> str | None:
    """A short label that may be absent."""
    return None if value is None else str(value)[:120]


def positive(value: object) -> int:
    """A sequence number."""
    number = int(str(value))
    if number < 0:
        raise ValueError("negative")
    return number


def sources(value: object) -> tuple[FromUpload | FromFile, ...]:
    """The attachments of a send: ready uploads or File Manager files."""
    if value in (None, []):
        return ()
    if not isinstance(value, list):
        raise ValueError("attachments is not a list")
    found: list[FromUpload | FromFile] = []
    for item in value:
        if not isinstance(item, dict):
            raise ValueError("attachment is not an object")
        if item.get("upload_id"):
            found.append(FromUpload(uuid_of(item["upload_id"])))
        elif item.get("file_id"):
            found.append(FromFile(uuid_of(item["file_id"])))
        else:
            raise ValueError("attachment has no source")
    return tuple(found)


async def send_error(socket: GatewaySocket, code: str) -> None:
    """Tell the client a frame was refused; the socket stays open."""
    await socket.send_json({"type": "error", "code": code})
