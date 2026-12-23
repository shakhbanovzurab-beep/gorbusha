"""The T-Bank acquiring client: Init, the signed notification and its token."""

import hashlib
import hmac
from dataclasses import dataclass
from typing import Any, Final

import httpx
import structlog

TIMEOUT: Final = httpx.Timeout(10.0, connect=5.0)
log = structlog.stdlib.get_logger(__name__)


class TbankError(Exception):
    """The acquirer refused or did not answer."""


@dataclass(frozen=True, slots=True)
class Invoice:
    """What the payer is asked to pay, and where the provider answers and returns them."""

    order_id: str
    amount_minor: int
    description: str
    notification_url: str
    success_url: str
    fail_url: str


@dataclass(frozen=True, slots=True)
class TbankPayment:
    """The provider's payment id and the page the payer opens."""

    payment_id: str
    payment_url: str


def token_of(values: dict[str, Any], password: str) -> str:
    """The provider's token: sorted scalar values plus the password, SHA-256."""
    parts = [
        _token_part(value)
        for key, value in sorted(values.items())
        if key != "Token" and value is not None and not isinstance(value, dict | list)
    ]
    return hashlib.sha256(("".join(parts) + password).encode()).hexdigest()


def _token_part(value: object) -> str:
    """A JSON scalar as the provider writes it; booleans are lowercase, unlike Python."""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


class TbankClient:
    """One process's test acquiring client."""

    def __init__(
        self,
        http: httpx.AsyncClient,
        terminal_key: str,
        password: str,
        api_url: str,
    ) -> None:
        self._http = http
        self._terminal_key = terminal_key
        self._password = password
        self._api_url = api_url.rstrip("/")

    async def init(self, invoice: Invoice) -> TbankPayment:
        """Create a payment page for the invoice."""
        payload: dict[str, Any] = {
            "TerminalKey": self._terminal_key,
            "Amount": invoice.amount_minor,
            "OrderId": invoice.order_id,
            "Description": invoice.description,
            "NotificationURL": invoice.notification_url,
            "SuccessURL": invoice.success_url,
            "FailURL": invoice.fail_url,
        }
        payload["Token"] = token_of(payload, self._password)
        try:
            response = await self._http.post(f"{self._api_url}/Init", json=payload, timeout=TIMEOUT)
        except httpx.HTTPError as error:
            log.warning("Т-Банк не ответил", error_type=type(error).__name__)
            raise TbankError from error
        if response.status_code >= 400:
            log.warning("Т-Банк отклонил Init", status=response.status_code)
            raise TbankError
        try:
            body = response.json()
        except ValueError as error:
            raise TbankError from error
        if not body.get("Success"):
            log.warning("Т-Банк отказал в платеже", error_code=body.get("ErrorCode"))
            raise TbankError
        payment_id = body.get("PaymentId")
        payment_url = body.get("PaymentURL")
        if not payment_id or not payment_url:
            raise TbankError
        # Документация показывает PaymentURL без схемы; браузеру нужен абсолютный адрес.
        url = str(payment_url)
        if not url.startswith(("http://", "https://")):
            url = f"https://{url}"
        return TbankPayment(str(payment_id), url)

    def signed(self, payload: dict[str, Any]) -> bool:
        """Whether the notification's Token is the provider's over the same fields."""
        token = payload.get("Token")
        if not isinstance(token, str):
            return False
        return hmac.compare_digest(token_of(payload, self._password), token)
