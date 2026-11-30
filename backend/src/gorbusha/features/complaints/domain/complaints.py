"""Complaints about a supplier or a store (moderation plan).

A complaint names one target account and one reason. Its number is per home, so the public
reference carries the home: `C-RU-000042`. A person may not keep two open complaints about
the same target and reason; a rejected or closed one may be filed again.
"""

from enum import StrEnum
from typing import Final


class TargetKind(StrEnum):
    SUPPLIER = "supplier"
    STORE = "store"


class Reason(StrEnum):
    FRAUD = "fraud"
    RULES = "rules"
    FALSE_INFO = "false_info"
    SERVICE = "service"
    SUSPICIOUS = "suspicious"
    OTHER = "other"


class Status(StrEnum):
    NEW = "new"
    REVIEWING = "reviewing"
    CONFIRMED = "confirmed"
    REJECTED = "rejected"
    CLOSED = "closed"


class EventKind(StrEnum):
    STATUS = "status"
    COMMENT = "comment"
    REQUEST_INFO = "request_info"
    WARNING = "warning"
    RESTRICT = "restrict"
    BLOCK = "block"
    UNBLOCK = "unblock"


OPEN_STATUSES: Final = (Status.NEW.value, Status.REVIEWING.value, Status.CONFIRMED.value)
MAX_DESCRIPTION: Final = 5_000
MAX_EVENT_BODY: Final = 5_000
MAX_ATTACHMENTS: Final = 5
MAX_ATTACHMENT_BYTES: Final = 10 * 1024 * 1024
MAX_TOTAL_ATTACHMENT_BYTES: Final = 25 * 1024 * 1024


def reference(home: str, number: int) -> str:
    """The public number, unique across both homes."""
    return f"C-{home.upper()}-{number:06d}"
