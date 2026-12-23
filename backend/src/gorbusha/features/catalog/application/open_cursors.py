"""The keyset cursors of the open catalogue's pages: a name with an id, or an id alone."""

import base64
import binascii
from uuid import UUID

from gorbusha.core.pagination.cursor import InvalidCursorError


def named_cursor(name: str, identifier: UUID) -> str:
    """The position after a row of a page ordered by name."""
    return _encode(f"{name}|{identifier}")


def named_position(value: str | None) -> tuple[str, UUID] | None:
    """The name and id a cursor stands for; a foreign cursor is refused."""
    if not value:
        return None
    try:
        name, identifier = _decode(value).split("|", 1)
        return name, UUID(identifier)
    except (ValueError, UnicodeDecodeError, binascii.Error) as error:
        raise InvalidCursorError from error


def id_cursor(identifier: UUID) -> str:
    """The position after a row of a page ordered by id."""
    return _encode(str(identifier))


def id_position(value: str | None) -> UUID | None:
    """The id a cursor stands for; a foreign cursor is refused."""
    if not value:
        return None
    try:
        return UUID(_decode(value))
    except (ValueError, UnicodeDecodeError, binascii.Error) as error:
        raise InvalidCursorError from error


def _encode(text: str) -> str:
    return base64.urlsafe_b64encode(text.encode()).decode().rstrip("=")


def _decode(value: str) -> str:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4)).decode()
