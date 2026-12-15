"""Incoming HTML made safe, text cut without breaking emoji, folder names decoded (ADR 0100)."""

import pytest

from gorbusha.features.mail.domain.html import sanitize
from gorbusha.features.mail.domain.text import cut, html_to_text, snippet_of
from gorbusha.features.mail.infrastructure.utf7 import decode_folder, encode_folder

ATTACKS = (
    "<script>alert(1)</script>",
    '<img src="x" onerror="alert(1)">',
    '<a href="javascript:alert(1)">x</a>',
    '<a href="data:text/html;base64,PHNjcmlwdD4=">x</a>',
    '<iframe src="https://evil.example"></iframe>',
    '<form action="https://evil.example"><input name="password"></form>',
    '<div style="background-image:url(https://track.example/p.gif)">x</div>',
    "<style>body{background:url(https://track.example/p.gif)}</style>",
    "<svg><script>alert(1)</script></svg>",
    '<img src="data:image/svg+xml;base64,PHN2Zz4=">',
    '<object data="x.swf"></object><embed src="x.swf">',
    '<link rel="stylesheet" href="https://evil.example/s.css">',
    '<meta http-equiv="refresh" content="0;url=https://evil.example">',
)


@pytest.mark.parametrize("attack", ATTACKS)
def test_no_active_or_remote_content_survives(attack: str) -> None:
    cleaned = sanitize(f"<p>Здравствуйте</p>{attack}", {}).html.lower()

    for marker in (
        "<script",
        "onerror",
        "javascript:",
        "<iframe",
        "<form",
        "<input",
        "url(",
        "<style",
        "<svg",
        "data:text",
        "<object",
        "<embed",
        "<link",
        "<meta",
    ):
        assert marker not in cleaned
    assert "здравствуйте" in cleaned


def test_formatting_tables_quotes_and_pictures_are_kept() -> None:
    markup = (
        '<div style="color:#333;font-family:Arial;font-size:14px">Привет 👨‍👩‍👧</div>'
        '<table cellpadding="4" bgcolor="#fafafa"><tr><td colspan="2" style="padding:8px">'
        "<b>Итого</b>: 120 000 ₽</td></tr></table><ul><li>Пункт</li></ul>"
        '<div class="gmail_quote other"><blockquote type="cite">Старое</blockquote></div>'
        '<img src="cid:logo@x" alt="logo"><img src="https://cdn.example/a.png" width="1">'
        '<a href="https://gorbusha.tech">ссылка</a>'
    )

    safe = sanitize(markup, {"logo@x": "https://bucket.example/logo.png"})

    assert 'style="color:#333;font-family:Arial;font-size:14px"' in safe.html
    assert 'colspan="2"' in safe.html
    assert "<ul>" in safe.html
    assert "👨‍👩‍👧" in safe.html
    assert 'class="gmail_quote"' in safe.html
    assert "other" not in safe.html
    assert 'src="https://bucket.example/logo.png"' in safe.html
    assert 'target="_blank"' in safe.html
    assert "noopener" in safe.html
    assert safe.remote_images == 1


def test_text_is_cut_on_a_whole_emoji() -> None:
    family = "👨‍👩‍👧"
    waving = "👋🏽"
    flag = "🇷🇺"

    assert cut("ab" + family, 4) == "ab"
    assert cut("ab" + waving, 3) == "ab"
    assert cut("a" + flag + "b", 2) == "a"
    assert cut("привет", 10) == "привет"


def test_html_only_mail_has_readable_text_and_a_snippet_without_the_quote() -> None:
    text = html_to_text(
        "<div>Добрый день!<br>Пришлите счёт.</div><script>x()</script><p>Спасибо</p>"
    )

    assert text == "Добрый день!\nПришлите счёт.\n\nСпасибо"
    assert snippet_of("Новое\n> старое письмо\n> ещё", 100) == "Новое"


def test_folder_names_round_trip_in_modified_utf7() -> None:
    for name in ("Отправленные", "Работа & дом", "INBOX", "Поставщики 📦"):
        assert decode_folder(encode_folder(name)) == name
    assert decode_folder("&BB4EQgQ,BEAEMAQyBDsENQQ9BD0ESwQ1-") == "Отправленные"
