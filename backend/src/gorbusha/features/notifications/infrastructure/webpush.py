"""The pywebpush adapter: one encrypted HTTP POST to the browser push service."""

import asyncio
from typing import Final

from pywebpush import WebPushException, webpush  # type: ignore[import-untyped]

from gorbusha.features.notifications.application.delivery_models import PushOptions
from gorbusha.features.notifications.domain.delivery import (
    OutcomeKind,
    PushOutcome,
    outcome_of_status,
)
from gorbusha.features.notifications.infrastructure.sealing import PushCredentials

REQUEST_TIMEOUT_SECONDS: Final = 10.0


class WebPushSender:
    """Sends one payload to one subscription through pywebpush.

    pywebpush is synchronous; the blocking call runs in a worker thread so the event loop
    never waits on a push provider. Error messages of the provider are never kept: they can
    contain the endpoint URL, which is a capability. Only the HTTP status and a closed code
    survive.
    """

    def __init__(self, private_key: str, subject: str) -> None:
        self._private_key = private_key
        self._subject = subject

    async def send(
        self, credentials: PushCredentials, payload: str, options: PushOptions
    ) -> PushOutcome:
        """POST the payload with VAPID authentication and classify the answer."""
        if len(payload.encode("utf-8")) > 4096:
            return PushOutcome(OutcomeKind.FAILED, None, "payload")
        return await asyncio.to_thread(self._send, credentials, payload, options)

    def _send(
        self, credentials: PushCredentials, payload: str, options: PushOptions
    ) -> PushOutcome:
        subscription = {
            "endpoint": credentials.endpoint,
            "keys": {"p256dh": credentials.p256dh, "auth": credentials.auth},
        }
        try:
            response = webpush(
                subscription_info=subscription,
                data=payload,
                vapid_private_key=self._private_key,
                vapid_claims={"sub": self._subject},
                timeout=REQUEST_TIMEOUT_SECONDS,
                ttl=options.ttl_seconds,
                headers={"Urgency": options.urgency},
            )
        except WebPushException as error:
            response = getattr(error, "response", None)
            if response is None:
                return PushOutcome(OutcomeKind.RETRY, None, "provider_error")
            return outcome_of_status(int(response.status_code))
        except TimeoutError:
            return PushOutcome(OutcomeKind.RETRY, None, "timeout")
        except OSError:
            return PushOutcome(OutcomeKind.RETRY, None, "connection")
        except ValueError:
            return PushOutcome(OutcomeKind.FAILED, None, "payload")
        status = int(getattr(response, "status_code", 201))
        return outcome_of_status(status)
