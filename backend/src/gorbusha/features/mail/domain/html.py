"""Incoming HTML made safe to show (ADR 0100): an allow-list, then the cabinet's sandbox.

Tags, attributes and CSS properties are allowed by name; scripts, forms, frames, `<style>`,
event handlers and `javascript:` links never pass. `cid:` pictures point at the message's own
files. Remote pictures are kept as they are and counted: the cabinet's sandbox blocks them by
its CSP until the person allows them, so a tracking pixel is not loaded by opening a message.
The quote containers of common clients keep their class or id, so the reader can fold them.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

import nh3

TAGS: Final = frozenset(
    {
        "a",
        "abbr",
        "address",
        "b",
        "big",
        "blockquote",
        "br",
        "caption",
        "center",
        "cite",
        "code",
        "col",
        "colgroup",
        "dd",
        "del",
        "details",
        "dfn",
        "div",
        "dl",
        "dt",
        "em",
        "figcaption",
        "figure",
        "font",
        "h1",
        "h2",
        "h3",
        "h4",
        "h5",
        "h6",
        "hr",
        "i",
        "img",
        "ins",
        "kbd",
        "li",
        "mark",
        "ol",
        "p",
        "pre",
        "q",
        "s",
        "samp",
        "small",
        "span",
        "strike",
        "strong",
        "sub",
        "summary",
        "sup",
        "table",
        "tbody",
        "td",
        "tfoot",
        "th",
        "thead",
        "tr",
        "tt",
        "u",
        "ul",
        "wbr",
    }
)
COMMON: Final = frozenset(
    {"style", "align", "valign", "dir", "lang", "title", "width", "height", "bgcolor"}
)
ATTRIBUTES: Final[dict[str, set[str]]] = {
    "*": set(COMMON),
    "a": {"href", "name"},
    "img": {"src", "alt", "border"},
    "font": {"color", "face", "size"},
    "table": {"border", "cellpadding", "cellspacing"},
    "td": {"colspan", "rowspan", "nowrap"},
    "th": {"colspan", "rowspan", "nowrap", "scope"},
    "col": {"span"},
    "colgroup": {"span"},
    "ol": {"start", "type"},
    "ul": {"type"},
    "blockquote": {"type", "cite", "class"},
    "div": {"class", "id"},
}
STYLES: Final = frozenset(
    {
        "color",
        "background-color",
        "font",
        "font-family",
        "font-size",
        "font-style",
        "font-weight",
        "font-variant",
        "line-height",
        "letter-spacing",
        "word-spacing",
        "text-align",
        "text-decoration",
        "text-transform",
        "text-indent",
        "vertical-align",
        "white-space",
        "word-break",
        "word-wrap",
        "overflow-wrap",
        "direction",
        "margin",
        "margin-top",
        "margin-right",
        "margin-bottom",
        "margin-left",
        "padding",
        "padding-top",
        "padding-right",
        "padding-bottom",
        "padding-left",
        "border",
        "border-top",
        "border-right",
        "border-bottom",
        "border-left",
        "border-color",
        "border-style",
        "border-width",
        "border-radius",
        "border-collapse",
        "border-spacing",
        "width",
        "max-width",
        "min-width",
        "height",
        "max-height",
        "min-height",
        "display",
        "table-layout",
        "list-style-type",
        "float",
        "clear",
        "opacity",
        "overflow",
    }
)
# Цитаты Gmail, Yahoo, Thunderbird, Apple Mail и Outlook: читатель сворачивает их.
QUOTE_CLASSES: Final = frozenset({"gmail_quote", "gmail_attr", "yahoo_quoted", "moz-cite-prefix"})
QUOTE_IDS: Final = frozenset(
    {"divRplyFwdMsg", "appendonsend", "mail-editor-reference-message-container"}
)
SCHEMES: Final = frozenset({"http", "https", "mailto", "tel", "cid", "data"})


@dataclass(frozen=True, slots=True)
class SafeHtml:
    """The cleaned HTML and how many pictures it would load from the network."""

    html: str
    remote_images: int


class _Filter:
    """Decides each attribute's value and counts the remote pictures it lets through."""

    def __init__(self, inline: Mapping[str, str]) -> None:
        self.inline = inline
        self.remote = 0

    def __call__(self, tag: str, attribute: str, value: str) -> str | None:
        if tag == "img" and attribute == "src":
            return self._image(value.strip())
        if tag == "a" and attribute == "href":
            return (
                value if value.lower().startswith(("http:", "https:", "mailto:", "tel:")) else None
            )
        if attribute == "class":
            return " ".join(item for item in value.split() if item in QUOTE_CLASSES) or None
        if attribute == "id":
            return value if value in QUOTE_IDS else None
        return value

    def _image(self, value: str) -> str | None:
        lowered = value.lower()
        if lowered.startswith("cid:"):
            return self.inline.get(value[4:].strip("<>"))
        if lowered.startswith("data:image/") and not lowered.startswith("data:image/svg"):
            return value
        if lowered.startswith(("https:", "http:")):
            self.remote += 1
            return value
        return None


def sanitize(markup: str, inline: Mapping[str, str]) -> SafeHtml:
    """The message's HTML with only safe markup; `inline` maps Content-IDs to links."""
    decide = _Filter(inline)
    cleaned = nh3.clean(
        markup,
        tags=set(TAGS),
        clean_content_tags={"script", "style", "title", "head", "template", "noscript"},
        attributes=ATTRIBUTES,
        attribute_filter=decide,
        url_schemes=set(SCHEMES),
        filter_style_properties=set(STYLES),
        link_rel="noopener noreferrer nofollow",
        set_tag_attribute_values={"a": {"target": "_blank"}},
        strip_comments=True,
    )
    return SafeHtml(cleaned, decide.remote)
