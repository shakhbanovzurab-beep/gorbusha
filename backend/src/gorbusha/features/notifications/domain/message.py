"""A bounded push message and the safe path it opens in the cabinet."""

import json
import re
from dataclasses import dataclass
from datetime import datetime
from typing import Final
from urllib.parse import unquote, urlsplit

from gorbusha.features.notifications.domain.categories import NotificationCategory
from gorbusha.features.notifications.domain.errors import NotificationRuleError

MAX_TITLE_LENGTH: Final = 80
MAX_BODY_LENGTH: Final = 500
MAX_URL_LENGTH: Final = 512
MAX_TAG_LENGTH: Final = 128
MAX_DEDUPE_LENGTH: Final = 128
MAX_PAYLOAD_BYTES: Final = 3500
TAG_FORM: Final = re.compile(r"^[A-Za-z0-9._:-]{0,128}$")
CALL_TAG: Final = re.compile(r"^call:(?P<id>[0-9a-f-]{36}):(?P<phase>ringing|missed|over)$")
DEDUPE_FORM: Final = re.compile(r"^[A-Za-z0-9._:-]{1,128}$")
CONTROL: Final = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")
PATHS: Final = ("/app", "/store", "/admin")


@dataclass(frozen=True, slots=True)
class NotificationMessage:
    """What a push says and where clicking it goes."""

    title: str
    body: str
    url: str
    category: NotificationCategory
    tag: str = ""

    @property
    def checked(self) -> NotificationMessage:
        """The normalized message; invalid values carry stable rule codes."""
        title = _text(self.title, MAX_TITLE_LENGTH, "push_title_invalid")
        body = _text(self.body, MAX_BODY_LENGTH, "push_body_invalid")
        url = validate_target_url(self.url)
        tag = self.tag.strip()
        if not TAG_FORM.fullmatch(tag):
            raise NotificationRuleError("push_tag_invalid")
        return NotificationMessage(title, body, url, self.category, tag)

    def payload(self, expires_at: datetime | None = None) -> str:
        """The JSON carried by Web Push; bounded to fit the browser's payload limit.

        A call's tag is `call:{id}:{phase}`. The device gets the phase as its own field and a
        tag without it, so the phases of one call replace each other's card.
        """
        data: dict[str, object] = {
            "title": self.title,
            "body": self.body,
            "url": self.url,
            "category": self.category.value,
            "tag": self.tag,
        }
        call = CALL_TAG.fullmatch(self.tag)
        if self.category is NotificationCategory.CALLS and call is not None:
            data["tag"] = f"call:{call['id']}"
            data["call"] = {
                "id": call["id"],
                "phase": call["phase"],
                "expires_at": None if expires_at is None else expires_at.isoformat(),
            }
        encoded = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        if len(encoded.encode("utf-8")) > MAX_PAYLOAD_BYTES:
            raise NotificationRuleError("push_payload_too_large")
        return encoded


def _text(value: str, limit: int, code: str) -> str:
    cleaned = CONTROL.sub("", value).strip()
    if not cleaned or len(cleaned) > limit:
        raise NotificationRuleError(code)
    return cleaned


def validate_target_url(url: str) -> str:
    """A path inside the cabinet; never an absolute URL, a protocol-relative URL or a fragment."""
    value = url.strip()
    if not value or len(value) > MAX_URL_LENGTH or CONTROL.search(value):
        raise NotificationRuleError("push_url_invalid")
    parts = urlsplit(value)
    if parts.scheme or parts.netloc or parts.fragment or value.startswith("//"):
        raise NotificationRuleError("push_url_invalid")
    path = unquote(parts.path)
    if "\\" in path or any(part in {".", ".."} for part in path.split("/")):
        raise NotificationRuleError("push_url_invalid")
    if not any(path == prefix or path.startswith(prefix + "/") for prefix in PATHS):
        raise NotificationRuleError("push_url_invalid")
    return value


def validate_dedupe_key(key: str | None) -> str | None:
    """An optional idempotency key; a blank key is refused rather than treated as absent."""
    if key is None:
        return None
    value = key.strip()
    if not DEDUPE_FORM.fullmatch(value):
        raise NotificationRuleError("push_dedupe_invalid")
    return value
