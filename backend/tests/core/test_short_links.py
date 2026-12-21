"""clck.ru short links: the short form when clck.ru answers one, None on any failure."""

import httpx

from gorbusha.core.short_links import ClckShortener

LONG = "https://gorbusha.test/v1/invoices/token"


def answering(status: int, text: str, asked: list[httpx.Request]) -> httpx.MockTransport:
    def handle(request: httpx.Request) -> httpx.Response:
        asked.append(request)
        return httpx.Response(status, text=text)

    return httpx.MockTransport(handle)


async def test_the_short_form_comes_back_and_clck_gets_the_full_url() -> None:
    asked: list[httpx.Request] = []
    shortener = ClckShortener(answering(200, "https://clck.ru/3Abc\n", asked))

    assert await shortener.shorten(LONG) == "https://clck.ru/3Abc"
    assert [(r.url.host, r.url.path, r.url.params["url"]) for r in asked] == [
        ("clck.ru", "/--", LONG)
    ]


async def test_an_error_page_or_a_plain_http_answer_is_no_short_link() -> None:
    asked: list[httpx.Request] = []

    assert await ClckShortener(answering(500, "https://clck.ru/x", asked)).shorten(LONG) is None
    assert await ClckShortener(answering(200, "http://clck.ru/x", asked)).shorten(LONG) is None
    assert await ClckShortener(answering(200, "<html>captcha</html>", asked)).shorten(LONG) is None


async def test_an_unreachable_clck_is_no_short_link() -> None:
    def refuse(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("refused", request=request)

    assert await ClckShortener(httpx.MockTransport(refuse)).shorten(LONG) is None
