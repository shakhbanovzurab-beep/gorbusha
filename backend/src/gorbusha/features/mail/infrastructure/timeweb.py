"""Timeweb Mail's mailbox API (G8.11): create a mailbox and set its password.

Only the mailbox management is here. Messages are read and sent over IMAP and SMTP; the
token never leaves this adapter, and a refusal carries a code, never the provider's body.
"""

from dataclasses import dataclass
from typing import Final

import httpx
import structlog

from gorbusha.features.mail.settings import TimewebMailSettings

TIMEOUT: Final = httpx.Timeout(15.0, connect=5.0)
log = structlog.stdlib.get_logger(__name__)


class MailProviderRefusedError(Exception):
    """Timeweb refused the mailbox operation; `code` is safe to store."""

    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


@dataclass(frozen=True, slots=True)
class TimewebMail:
    """The mailbox API of one Timeweb account."""

    client: httpx.AsyncClient
    token: str
    domain: str

    async def exists(self, local_part: str) -> bool:
        """Whether the domain already has this mailbox."""
        response = await self._call(
            "GET", f"/api/v2/mail/domains/{self.domain}/mailboxes/{local_part}"
        )
        if response.status_code == 404:
            return False
        if response.status_code != 200:
            raise _refused(response)
        return True

    async def create(self, local_part: str, password: str, owner_name: str) -> None:
        """Create the mailbox; an existing one gets the platform's password."""
        if await self.exists(local_part):
            await self.set_password(local_part, password)
            return
        response = await self._call(
            "POST",
            f"/api/v2/mail/domains/{self.domain}",
            {
                # Спецификация Timeweb называет поле `mailbox`, но v2 принимает только `login`
                # (проверено запросом 2026-12-11: без `login` ответ 400).
                "login": local_part,
                "password": password,
                "comment": "Gorbusha account",
                "owner_full_name": owner_name,
                "filter_status": True,
                "filter_action": "directory",
            },
        )
        if response.status_code == 409 and _provider_code(response) == "no_money":
            # 409 у Timeweb — не только «ящик есть»: при пустом балансе он тоже отвечает 409.
            _log_refusal(response, "Timeweb не создал ящик: на балансе нет денег")
            raise MailProviderRefusedError("provider_no_funds")
        if response.status_code == 409:
            # Timeweb считает имя занятым: если ящика при этом нет, имя держит удалённый ящик.
            _log_refusal(response, "Timeweb не создал ящик: имя занято")
            try:
                await self.set_password(local_part, password)
            except MailProviderRefusedError as error:
                if error.code == "mailbox_missing":
                    raise MailProviderRefusedError("mailbox_name_unavailable") from error
                raise
            return
        if response.status_code not in {200, 201}:
            raise _refused(response)

    async def set_password(self, local_part: str, password: str) -> None:
        """Set the mailbox's password (also adopts a mailbox made outside the platform)."""
        response = await self._call(
            "PATCH",
            f"/api/v2/mail/domains/{self.domain}/mailboxes/{local_part}",
            {"password": password},
        )
        if response.status_code not in {200, 201, 204}:
            raise _refused(response)

    async def _call(
        self, method: str, path: str, body: dict[str, object] | None = None
    ) -> httpx.Response:
        try:
            return await self.client.request(
                method,
                path,
                json=body,
                headers={"Authorization": f"Bearer {self.token}", "Accept": "application/json"},
                timeout=TIMEOUT,
            )
        except httpx.HTTPError as error:
            raise MailProviderRefusedError("provider_unreachable") from error


def timeweb_mail(settings: TimewebMailSettings, client: httpx.AsyncClient) -> TimewebMail:
    """The API client of the configured provider; the caller checks `configured`."""
    token = settings.timeweb_token.get_secret_value() if settings.timeweb_token else ""
    return TimewebMail(client, token, settings.timeweb_mail_domain or "")


def _code(status: int) -> str:
    if status in {401, 403}:
        return "provider_refused"
    if status == 429:
        return "provider_busy"
    if status == 404:
        # Ящика у провайдера нет (удалён в панели или не был создан): его создаёт повтор.
        return "mailbox_missing"
    return "provider_error"


def _refused(response: httpx.Response) -> MailProviderRefusedError:
    """The refusal to raise, logged with Timeweb's status, error code and message."""
    _log_refusal(response, "Timeweb отказал в операции с ящиком")
    return MailProviderRefusedError(_code(response.status_code))


def _log_refusal(response: httpx.Response, message: str) -> None:
    """Timeweb's status, error code and short message; the request body is never logged."""
    try:
        payload = response.json()
    except ValueError:
        payload = {}
    details = payload if isinstance(payload, dict) else {}
    provider_code, provider_message = details.get("error_code"), details.get("message")
    log.warning(
        message,
        status=response.status_code,
        provider_code=str(provider_code) if provider_code else None,
        provider_message=str(provider_message)[:300] if provider_message else None,
        path=response.request.url.path,
    )


def _provider_code(response: httpx.Response) -> str | None:
    """Timeweb's own error code from the answer's body, if it has one."""
    try:
        payload = response.json()
    except ValueError:
        return None
    code = payload.get("error_code") if isinstance(payload, dict) else None
    return str(code) if code else None
