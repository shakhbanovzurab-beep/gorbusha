"""Billing's payment settings (`BILLING_*`): the T-Bank terminal and the registration invoice."""

from collections.abc import Iterator

from pydantic import Field, HttpUrl, SecretStr

from gorbusha.core.config.gate import GateViolation
from gorbusha.core.config.loading import Settings
from gorbusha.core.config.sections import SettingsSection


class BillingSettings(SettingsSection):
    """The acquiring terminal and the one invoice a legal-entity registration pays."""

    billing_tbank_terminal_key: str | None = None
    billing_tbank_password: SecretStr | None = None
    billing_tbank_api_url: HttpUrl = HttpUrl("https://rest-api-test.tinkoff.ru/v2/")
    billing_tbank_notification_url: HttpUrl | None = None
    billing_tbank_success_url: HttpUrl | None = None
    billing_tbank_fail_url: HttpUrl | None = None
    # Тариф и сумма подписки при регистрации: 5 000 ₽ в минорных единицах.
    billing_registration_plan_slug: str = "business"
    billing_registration_amount_minor: int = Field(default=500_000, ge=1)


def billing_payments_configured(settings: Settings) -> Iterator[GateViolation]:
    """A registration cannot end without acquiring: the terminal and its three pages exist."""
    billing = settings.features.get(BillingSettings)
    if not billing.billing_tbank_terminal_key or billing.billing_tbank_password is None:
        yield GateViolation(
            "BILLING_TBANK_TERMINAL_KEY",
            "без терминала Т-Банка регистрация не может принять оплату",
        )
    for name, value in (
        ("BILLING_TBANK_NOTIFICATION_URL", billing.billing_tbank_notification_url),
        ("BILLING_TBANK_SUCCESS_URL", billing.billing_tbank_success_url),
        ("BILLING_TBANK_FAIL_URL", billing.billing_tbank_fail_url),
    ):
        if value is None:
            yield GateViolation(name, "без адреса страницы платёж не вернётся в кабинет")
