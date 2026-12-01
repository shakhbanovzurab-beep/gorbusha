"""The DaData party lookup used by a legal-entity registration.

Only the server holds the keys. The lookup returns the registry's public facts clipped to
the account's columns; the registration calls it again so the client cannot replace them.
"""

from typing import Any, Final

import httpx
import structlog
from pydantic import SecretStr

from gorbusha.features.identity.domain.company import (
    MAX_ADDRESS,
    MAX_CITY,
    MAX_CONTACT,
    MAX_LEGAL_NAME,
    MAX_NAME,
    CompanyFacts,
    clip,
)

TIMEOUT: Final = httpx.Timeout(5.0, connect=3.0)
log = structlog.stdlib.get_logger(__name__)


class DadataUnavailableError(Exception):
    """The registry did not answer; the registration cannot verify the company now."""


class DadataNotFoundError(Exception):
    """The INN is not a legal entity in the registry."""


class DadataClient:
    """One process's client of the DaData party endpoint."""

    def __init__(
        self,
        http: httpx.AsyncClient,
        api_key: SecretStr,
        secret_key: SecretStr,
        url: str,
    ) -> None:
        self._http = http
        self._api_key = api_key
        self._secret_key = secret_key
        self._url = url

    async def lookup(self, inn: str) -> CompanyFacts:
        """The legal entity behind an INN, or the registry's refusal."""
        try:
            response = await self._http.post(
                self._url,
                headers={
                    "Accept": "application/json",
                    "Authorization": f"Token {self._api_key.get_secret_value()}",
                    "X-Secret": self._secret_key.get_secret_value(),
                },
                json={"query": inn, "branch_type": "MAIN"},
                timeout=TIMEOUT,
            )
        except httpx.HTTPError as error:
            log.warning("DaData недоступна", error_type=type(error).__name__)
            raise DadataUnavailableError from error
        if response.status_code >= 500:
            log.warning("DaData ответила", status=response.status_code)
            raise DadataUnavailableError
        if response.status_code >= 400:
            log.warning("DaData отклонила запрос", status=response.status_code)
            raise DadataUnavailableError
        try:
            suggestions = response.json().get("suggestions") or []
        except ValueError as error:
            log.warning("DaData вернула не JSON")
            raise DadataUnavailableError from error
        if not suggestions:
            raise DadataNotFoundError
        data = suggestions[0].get("data") or {}
        return _facts(data)


def _facts(data: dict[str, Any]) -> CompanyFacts:
    name = data.get("name") or {}
    address = data.get("address") or {}
    address_data = address.get("data") or {}
    management = data.get("management") or {}
    individual = str(data.get("type") or "") == "INDIVIDUAL"
    return CompanyFacts(
        name=clip(str(name.get("short_with_opf") or name.get("short") or ""), MAX_NAME),
        legal_name=clip(str(name.get("full_with_opf") or name.get("full") or ""), MAX_LEGAL_NAME),
        inn=str(data.get("inn") or ""),
        kpp=str(data.get("kpp") or ""),
        # У ИП вместо ОГРН — ОГРНИП, и КПП нет.
        ogrn=str(data.get("ogrn") or data.get("ogrnip") or ""),
        address=clip(str(address.get("value") or ""), MAX_ADDRESS),
        city=clip(str(address_data.get("city") or ""), MAX_CITY),
        phone="",
        email="",
        contact_name=(
            _person_name(data)
            if individual
            else clip(str(management.get("name") or ""), MAX_CONTACT)
        ),
        status=str((data.get("state") or {}).get("status") or ""),
        legal=not individual,
    )


def _person_name(data: dict[str, Any]) -> str:
    """An entrepreneur's name in the form the person types: first name and surname."""
    name = data.get("name") or {}
    full = str(name.get("full") or name.get("short") or "").strip()
    for prefix in ("Индивидуальный предприниматель", "ИП"):
        if full.lower().startswith(prefix.lower()):
            full = full[len(prefix) :].strip()
            break
    parts = full.split()
    if len(parts) >= 2:
        return clip(f"{parts[1]} {parts[0]}", MAX_CONTACT)
    return clip(parts[0], MAX_CONTACT) if parts else ""
