"""The T-Bank client: the signed Init and the absolute payment page."""

import json

import httpx
import pytest

from gorbusha.features.billing.infrastructure.tbank import TbankClient, TbankError, token_of

PASSWORD = "secret"


def client_of(handler: object) -> TbankClient:
    """The acquirer over a mock transport."""
    return TbankClient(
        httpx.AsyncClient(transport=httpx.MockTransport(handler)),  # type: ignore[arg-type]
        "TinkoffBankTest",
        PASSWORD,
        "https://rest-api-test.tinkoff.ru/v2",
    )


async def test_a_schemeless_payment_page_becomes_absolute() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        assert body["Token"] == token_of(
            {key: value for key, value in body.items() if key != "Token"}, PASSWORD
        )
        return httpx.Response(
            200,
            json={
                "Success": True,
                "ErrorCode": "0",
                "PaymentId": "42",
                "PaymentURL": "pay.tbank.ru/new/abc",
            },
        )

    started = await client_of(handler).init(
        "order",
        500_000,
        "Подписка",
        notification_url="https://datrix.tech/v1/billing/tbank/notification",
        success_url="https://datrix.tech/app/register?paid=1",
        fail_url="https://datrix.tech/app/register?paid=0",
    )

    assert (started.payment_id, started.payment_url) == ("42", "https://pay.tbank.ru/new/abc")


async def test_a_refused_init_is_an_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"Success": False, "ErrorCode": "204"})

    with pytest.raises(TbankError):
        await client_of(handler).init(
            "order",
            500_000,
            "Подписка",
            notification_url="https://datrix.tech/v1/billing/tbank/notification",
            success_url="https://datrix.tech/app/register?paid=1",
            fail_url="https://datrix.tech/app/register?paid=0",
        )
