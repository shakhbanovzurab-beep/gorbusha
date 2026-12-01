"""The legal entity of a registration: the INN checksum, DaData's answer and the lookup route."""

from collections.abc import Callable
from dataclasses import replace

import pytest
from httpx import AsyncClient, MockTransport, Request, Response
from pydantic import SecretStr
from redis.asyncio import Redis

from gorbusha.core.kernel.homes import Home
from gorbusha.features.identity.domain.company import (
    CompanyError,
    CompanyFacts,
    CompanyProblem,
    InvalidInnError,
    check_company,
    normalize_inn,
)
from gorbusha.features.identity.infrastructure.dadata import (
    DadataClient,
    DadataNotFoundError,
    DadataUnavailableError,
)
from tests.features.identity.registration_bench import (
    SAMPLE_INN,
    BenchOptions,
    form,
    registration_bench,
)
from tests.harness.connections import fetch_rows
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot

URL = "https://suggestions.dadata.ru/suggestions/api/4_1/rs/findById/party"


def client_of(handler: Callable[[Request], Response]) -> DadataClient:
    """The registry client over a mock transport."""
    return DadataClient(
        AsyncClient(transport=MockTransport(handler)),
        SecretStr("api-key"),
        SecretStr("secret-key"),
        URL,
    )


def answer(payload: dict[str, object], status: int = 200) -> Response:
    """A JSON answer of the registry."""
    return Response(status, json=payload)


def test_an_inn_is_ten_or_twelve_digits_with_valid_checksums() -> None:
    assert normalize_inn(" 7707083893 ") == SAMPLE_INN
    assert normalize_inn(" 500100732259 ") == "500100732259"
    for broken in (
        "7707083894",
        "500100732258",
        "770708389",
        "77070838931",
        "77070838a3",
        "50010073225a",
        "",
    ):
        with pytest.raises(InvalidInnError):
            normalize_inn(broken)


def test_an_active_company_or_entrepreneur_with_names_is_accepted() -> None:
    active = CompanyFacts(
        name="ПАО Сбербанк",
        legal_name="ПАО Сбербанк",
        inn=SAMPLE_INN,
        kpp="",
        ogrn="",
        address="",
        city="",
        phone="",
        email="",
        contact_name="",
        status="ACTIVE",
        legal=True,
    )
    check_company(active)
    check_company(replace(active, legal=False, inn="500100732259"))
    for broken, problem in (
        (replace(active, status="LIQUIDATED"), CompanyProblem.INACTIVE),
        (replace(active, name=" "), CompanyProblem.INCOMPLETE),
    ):
        with pytest.raises(CompanyError) as refused:
            check_company(broken)
        assert refused.value.problem is problem


async def test_the_registry_facts_are_clipped_to_the_account_columns() -> None:
    def handler(request: Request) -> Response:
        assert request.headers["Authorization"] == "Token api-key"
        assert request.headers["X-Secret"] == "secret-key"
        assert request.content == b'{"query":"7707083893","branch_type":"MAIN"}'
        return answer(
            {
                "suggestions": [
                    {
                        "data": {
                            "inn": SAMPLE_INN,
                            "kpp": "773601001",
                            "ogrn": "1027700132195",
                            "type": "LEGAL",
                            "name": {
                                "short_with_opf": "ПАО Сбербанк",
                                "full_with_opf": "Публичное акционерное общество «Сбербанк России»",
                            },
                            "address": {
                                "value": "г Москва, ул Вавилова, д 19",
                                "data": {"city": "Москва"},
                            },
                            "management": {"name": "Греф Герман Оскарович"},
                            "state": {"status": "ACTIVE"},
                        }
                    }
                ]
            }
        )

    found = await client_of(handler).lookup(SAMPLE_INN)

    assert (found.name, found.legal_name, found.city, found.inn) == (
        "ПАО Сбербанк",
        "Публичное акционерное общество «Сбербанк России»",
        "Москва",
        SAMPLE_INN,
    )
    assert (found.kpp, found.ogrn, found.contact_name, found.status) == (
        "773601001",
        "1027700132195",
        "Греф Герман Оскарович",
        "ACTIVE",
    )
    assert found.legal is True


async def test_an_entrepreneur_keeps_the_ogrnip_and_has_no_kpp() -> None:
    def handler(request: Request) -> Response:
        assert request.content == b'{"query":"500100732259","branch_type":"MAIN"}'
        return answer(
            {
                "suggestions": [
                    {
                        "data": {
                            "inn": "500100732259",
                            "ogrnip": "304500116000157",
                            "type": "INDIVIDUAL",
                            "name": {
                                "short": "ИП Иванов И.И.",
                                "full": "Индивидуальный предприниматель Иванов Иван Иванович",
                            },
                            "address": {"value": "г Москва", "data": {"city": "Москва"}},
                            "state": {"status": "ACTIVE"},
                        }
                    }
                ]
            }
        )

    found = await client_of(handler).lookup("500100732259")

    assert (found.name, found.legal_name, found.legal) == (
        "ИП Иванов И.И.",
        "Индивидуальный предприниматель Иванов Иван Иванович",
        False,
    )
    assert (found.kpp, found.ogrn, found.contact_name) == (
        "",
        "304500116000157",
        "Иван Иванов",
    )


async def test_an_empty_registry_answer_is_not_found() -> None:
    with pytest.raises(DadataNotFoundError):
        await client_of(lambda request: answer({"suggestions": []})).lookup(SAMPLE_INN)


@pytest.mark.parametrize("status", [403, 500])
async def test_a_refused_or_broken_registry_answer_is_unavailable(status: int) -> None:
    with pytest.raises(DadataUnavailableError):
        await client_of(lambda request: answer({}, status)).lookup(SAMPLE_INN)


async def test_a_non_json_answer_is_unavailable() -> None:
    with pytest.raises(DadataUnavailableError):
        await client_of(lambda request: Response(200, text="<html>")).lookup(SAMPLE_INN)


async def test_the_form_autofills_the_company_by_inn(
    homes: DatabaseAccess, valkey: Redis, redis_cache: Redis
) -> None:
    async with registration_bench(homes.transactions, valkey, redis_cache) as bench:
        found = await bench.http.get("/v1/auth/register/company", params={"inn": SAMPLE_INN})

    assert found.status_code == 200, found.text
    assert found.json() == {
        "name": "ПАО Сбербанк",
        "legal_name": "Публичное акционерное общество «Сбербанк России»",
        "inn": SAMPLE_INN,
        "kpp": "773601001",
        "ogrn": "1027700132195",
        "address": "г Москва, ул Вавилова, д 19",
        "city": "Москва",
        "contact_name": "Греф Герман Оскарович",
        "status": "ACTIVE",
    }


async def test_a_broken_inn_checksum_is_refused_by_the_lookup(
    homes: DatabaseAccess, valkey: Redis, redis_cache: Redis
) -> None:
    async with registration_bench(homes.transactions, valkey, redis_cache) as bench:
        refused = await bench.http.get("/v1/auth/register/company", params={"inn": "7707083894"})

    assert refused.status_code == 422
    assert refused.json()["error"]["code"] == "inn_invalid"


async def test_a_twelve_digit_inn_starts_an_entrepreneurs_registration(
    homes: DatabaseAccess, run_slot: RunSlot, valkey: Redis, redis_cache: Redis
) -> None:
    async with registration_bench(homes.transactions, valkey, redis_cache) as bench:
        started = await bench.http.post(
            "/v1/auth/register", json={**form("ip@example.com"), "inn": "500100732259"}
        )

    assert started.status_code == 202, started.text
    rows = await fetch_rows(
        run_slot.claimed.connections[Home.RU],
        "SELECT inn, company_name, account_kind FROM pending_registrations",
    )
    assert [dict(row) for row in rows] == [
        {"inn": "500100732259", "company_name": "ИП Иванов И.И.", "account_kind": "supplier"}
    ]


async def test_without_the_registry_the_lookup_answers_503(
    homes: DatabaseAccess, valkey: Redis, redis_cache: Redis
) -> None:
    async with registration_bench(
        homes.transactions, valkey, redis_cache, BenchOptions(company_unavailable=True)
    ) as bench:
        refused = await bench.http.get("/v1/auth/register/company", params={"inn": SAMPLE_INN})
        started = await bench.http.post("/v1/auth/register", json=form("no-registry@example.com"))

    assert refused.status_code == 503
    assert refused.json()["error"]["code"] == "company_lookup_unavailable"
    assert started.status_code == 503
    assert started.json()["error"]["code"] == "company_lookup_unavailable"
