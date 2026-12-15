"""IMAP folder names in modified UTF-7 (RFC 3501 §5.1.3): Cyrillic travels as `&BB4EQgQ,-`."""

import base64
import re
from typing import Final

SHIFTED: Final = re.compile(r"&([^-]*)-")


def decode_folder(name: str) -> str:
    """The name a person reads; a malformed shift sequence is kept as the server wrote it."""

    def plain(match: re.Match[str]) -> str:
        body = match.group(1)
        if not body:
            return "&"
        padded = body.replace(",", "/") + "=" * (-len(body) % 4)
        try:
            return base64.b64decode(padded, validate=True).decode("utf-16-be")
        except ValueError:
            return match.group(0)

    return SHIFTED.sub(plain, name)


def encode_folder(name: str) -> str:
    """The server's form of a name a person typed."""
    out: list[str] = []
    pending: list[str] = []

    def flush() -> None:
        if pending:
            raw = "".join(pending).encode("utf-16-be")
            out.append("&" + base64.b64encode(raw).decode().rstrip("=").replace("/", ",") + "-")
            pending.clear()

    for char in name:
        if char == "&":
            flush()
            out.append("&-")
        elif 0x20 <= ord(char) <= 0x7E:
            flush()
            out.append(char)
        else:
            pending.append(char)
    flush()
    return "".join(out)
