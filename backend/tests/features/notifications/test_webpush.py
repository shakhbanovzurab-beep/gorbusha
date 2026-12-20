"""The pywebpush adapter classifies answers without exposing the provider's error text."""

import asyncio
from typing import Never

import pytest
from pywebpush import WebPushException  # type: ignore[import-untyped]

from gorbusha.features.notifications.domain.delivery import OutcomeKind
from gorbusha.features.notifications.infrastructure import webpush as adapter
from gorbusha.features.notifications.infrastructure.sealing import PushCredentials

CREDENTIALS = PushCredentials(
    endpoint="https://fcm.googleapis.com/fcm/send/token",
    p256dh="BAdLouQyLdaNb_A2Ke0ok1XP8W-VyRHFo0pQR2d2YGIPSOXrrFGZ0bn5BFx_vEY4XXjengQmLl47OawixxSNNuk",
    auth="AQIDBAUGBwgJCgsMDQ4PEA",
)


class Response:
    def __init__(self, status: int) -> None:
        self.status_code = status


def sender() -> adapter.WebPushSender:
    return adapter.WebPushSender("private", "mailto:support@gorbusha.tech", 86_400)


def test_a_successful_answer_is_sent(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(adapter, "webpush", lambda **kwargs: Response(201))
    result = asyncio.run(sender().send(CREDENTIALS, "{}"))
    assert (result.kind, result.http_status) == (OutcomeKind.SENT, 201)


def test_a_gone_endpoint_is_expired(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(**_kwargs: object) -> Never:
        raise WebPushException("endpoint https://secret.example", response=Response(410))

    monkeypatch.setattr(adapter, "webpush", refuse)
    result = asyncio.run(sender().send(CREDENTIALS, "{}"))
    assert (result.kind, result.http_status, result.error_code) == (
        OutcomeKind.EXPIRED,
        410,
        "http_410",
    )


def test_server_and_transport_failures_retry_and_bad_input_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def refuse(**_kwargs: object) -> Never:
        raise WebPushException("provider failed", response=Response(503))

    monkeypatch.setattr(adapter, "webpush", refuse)
    retry = asyncio.run(sender().send(CREDENTIALS, "{}"))
    assert (retry.kind, retry.error_code) == (OutcomeKind.RETRY, "http_5xx")

    def timeout(**_kwargs: object) -> Never:
        raise TimeoutError

    monkeypatch.setattr(adapter, "webpush", timeout)
    late = asyncio.run(sender().send(CREDENTIALS, "{}"))
    assert (late.kind, late.error_code) == (OutcomeKind.RETRY, "timeout")

    huge = asyncio.run(sender().send(CREDENTIALS, "x" * 5000))
    assert (huge.kind, huge.error_code) == (OutcomeKind.FAILED, "payload")
