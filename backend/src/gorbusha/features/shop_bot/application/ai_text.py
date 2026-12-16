"""Rendering the AI assistant's Markdown as safe Telegram HTML without emoji."""

import re
from html import escape

_BOLD = re.compile(r"\*\*(.+?)\*\*", re.DOTALL)
_ITALIC = re.compile(r"(?<!\*)\*([^*\n]+)\*(?!\*)")
_CODE = re.compile(r"`([^`\n]+)`")
_LINK = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")
_EMOJI = re.compile("[\U0001f000-\U0001faff\u2600-\u27bf\u2b00-\u2bff\ufe0f]")


def telegram_text(value: str) -> str:
    """Telegram HTML from a model's text: no emoji, escape it, then render simple Markdown."""
    text = escape(_EMOJI.sub("", value))
    text = _LINK.sub(lambda match: f'<a href="{match.group(2)}">{match.group(1)}</a>', text)
    text = _BOLD.sub(r"<b>\1</b>", text)
    text = _ITALIC.sub(r"<i>\1</i>", text)
    return _CODE.sub(r"<code>\1</code>", text).strip()
