"""Pure notification rules: endpoints, keys, messages, switches and delivery outcomes."""

import base64
import json
from datetime import timedelta

import pytest

from gorbusha.composition.features import FEATURES, feature_settings_sections
from gorbusha.core.config.loading import ConfigurationError, load_settings
from gorbusha.features.notifications.domain.categories import (
    NotificationCategory,
    NotificationPreferences,
)
from gorbusha.features.notifications.domain.delivery import (
    MAX_ATTEMPTS,
    OutcomeKind,
    outcome_of_status,
    pause_after,
)
from gorbusha.features.notifications.domain.errors import NotificationRuleError
from gorbusha.features.notifications.domain.message import (
    NotificationMessage,
    validate_dedupe_key,
    validate_target_url,
)
from gorbusha.features.notifications.domain.subscription import (
    PushSubscriptionDraft,
    validate_endpoint,
)
from gorbusha.features.notifications.domain.texts import order_status_message, push_test_message
from gorbusha.features.notifications.settings import notifications_vapid_configured
from tests.core.config.sample_environ import (
    SAMPLE_VAPID_PRIVATE_KEY,
    SAMPLE_VAPID_PUBLIC_KEY,
    local_environ,
)


def b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def keys() -> tuple[str, str]:
    return b64(b"\x04" + bytes(range(64))), b64(bytes(range(16)))


@pytest.mark.parametrize(
    "endpoint",
    [
        "https://fcm.googleapis.com/fcm/send/abc",
        "https://updates.push.services.mozilla.com/wpush/v2/token",
        "https://web.push.apple.com/Q2V",
        "https://wns2-par02p.notify.windows.com/w/?token=abc",
    ],
)
def test_known_browser_push_endpoints_are_accepted(endpoint: str) -> None:
    assert validate_endpoint(endpoint) == endpoint


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://fcm.googleapis.com/fcm/send/abc",
        "https://example.com/push",
        "https://127.0.0.1/push",
        "https://user:pass@fcm.googleapis.com/push",
        "https://fcm.googleapis.com/push#fragment",
        "https://fcm.googleapis.com./push",
        "https://fcm.googleapis.com/" + "a" * 3000,
        "javascript:alert(1)",
    ],
)
def test_unknown_or_unsafe_endpoints_are_refused(endpoint: str) -> None:
    with pytest.raises(NotificationRuleError, match="push_endpoint_invalid"):
        validate_endpoint(endpoint)


def test_subscription_keys_are_checked_and_hashed() -> None:
    p256dh, auth = keys()
    draft = PushSubscriptionDraft(
        endpoint="https://fcm.googleapis.com/fcm/send/token",
        p256dh=p256dh,
        auth=auth,
        device_name="  Works laptop  ",
    ).checked
    assert draft.device_name == "Works laptop"
    assert draft.endpoint_host == "fcm.googleapis.com"
    assert len(draft.endpoint_hash) == 64

    for point, secret in (
        (b64(b"\x04" + bytes(10)), auth),
        (p256dh, b64(bytes(8))),
        ("not base64!", auth),
        (b64(b"\x02" + bytes(64)), auth),
    ):
        with pytest.raises(NotificationRuleError, match="push_keys_invalid"):
            _ = PushSubscriptionDraft(
                "https://fcm.googleapis.com/fcm/send/x", point, secret
            ).checked


def test_push_messages_and_target_urls_are_bounded_and_internal() -> None:
    message = NotificationMessage(
        title="  Order shipped  ",
        body="The parcel is on its way.",
        url="/store/orders?status=shipped",
        category=NotificationCategory.ORDERS,
        tag="order-shipped",
    ).checked
    assert message.title == "Order shipped"
    assert json.loads(message.payload())["url"] == "/store/orders?status=shipped"
    assert push_test_message("ru").body.startswith("Push-")
    assert "отменён" in order_status_message("ru", "store", "cancelled").body

    for url in (
        "https://evil.example/app/orders",
        "//evil.example/app/orders",
        "/app/../secret",
        "/evil/orders",
        "/app/orders#fragment",
        "javascript:alert(1)",
    ):
        with pytest.raises(NotificationRuleError, match="push_url_invalid"):
            validate_target_url(url)
    assert validate_target_url("/app/orders") == "/app/orders"
    with pytest.raises(NotificationRuleError, match="push_title_invalid"):
        _ = NotificationMessage("", "body", "/app/orders", NotificationCategory.ORDERS).checked
    with pytest.raises(NotificationRuleError, match="push_payload_too_large"):
        NotificationMessage(
            "😀" * 80,
            "😀" * 500,
            "/app/" + "😀" * 400,
            NotificationCategory.ORDERS,
        ).checked.payload()
    assert validate_dedupe_key(None) is None
    with pytest.raises(NotificationRuleError, match="push_dedupe_invalid"):
        validate_dedupe_key("bad key")


def test_preferences_refuse_unknown_and_non_bool_values() -> None:
    prefs = NotificationPreferences().with_changes({"orders": False})
    assert prefs.allows(NotificationCategory.ORDERS) is False
    assert prefs.allows(NotificationCategory.SUPPORT) is True
    with pytest.raises(NotificationRuleError, match="notification_preference_unknown"):
        prefs.with_changes({"sms": True})
    with pytest.raises(NotificationRuleError, match="notification_preference_invalid"):
        prefs.with_changes({"orders": 1})


def test_outcomes_retry_expired_and_backoff() -> None:
    assert outcome_of_status(201).kind is OutcomeKind.SENT
    assert outcome_of_status(410).kind is OutcomeKind.EXPIRED
    assert outcome_of_status(404).kind is OutcomeKind.EXPIRED
    assert outcome_of_status(429).kind is OutcomeKind.RETRY
    assert outcome_of_status(503).kind is OutcomeKind.RETRY
    assert outcome_of_status(400).kind is OutcomeKind.FAILED
    assert pause_after(1) == timedelta(seconds=30)
    assert pause_after(2) == timedelta(seconds=60)
    assert pause_after(MAX_ATTEMPTS + 5) == timedelta(hours=1)


def test_vapid_settings_accept_a_pair_and_refuse_only_one() -> None:
    sections = feature_settings_sections(FEATURES)
    ok = load_settings(
        local_environ(
            NOTIFICATIONS_VAPID_PUBLIC_KEY=SAMPLE_VAPID_PUBLIC_KEY,
            NOTIFICATIONS_VAPID_PRIVATE_KEY=SAMPLE_VAPID_PRIVATE_KEY,
        ),
        sections,
    )
    assert ok.environment.value == "development"
    with pytest.raises(ConfigurationError) as raised:
        load_settings(
            local_environ(NOTIFICATIONS_VAPID_PUBLIC_KEY=SAMPLE_VAPID_PUBLIC_KEY),
            sections,
        )
    assert any("NOTIFICATIONS_VAPID_PRIVATE_KEY" in item for item in raised.value.problems)


def test_the_production_gate_requires_vapid_keys_when_push_is_on() -> None:
    settings = load_settings(local_environ(), feature_settings_sections(FEATURES))
    assert sorted(item.setting for item in notifications_vapid_configured(settings)) == [
        "NOTIFICATIONS_VAPID_PRIVATE_KEY",
        "NOTIFICATIONS_VAPID_PUBLIC_KEY",
    ]
    configured = load_settings(
        local_environ(
            NOTIFICATIONS_VAPID_PUBLIC_KEY=SAMPLE_VAPID_PUBLIC_KEY,
            NOTIFICATIONS_VAPID_PRIVATE_KEY=SAMPLE_VAPID_PRIVATE_KEY,
        ),
        feature_settings_sections(FEATURES),
    )
    assert list(notifications_vapid_configured(configured)) == []
