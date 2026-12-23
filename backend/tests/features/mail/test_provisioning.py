"""The account mailbox is made once, connected and retryable (G8.11)."""

import json
from typing import Any

import httpx
import pytest
from cryptography.fernet import Fernet
from pydantic import SecretStr
from sqlalchemy import select

from gorbusha.core.crypto.key_ring import FernetKeyRing
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.identity.contracts.account_opening import MailboxOutcome
from gorbusha.features.mail.application.provisioning import MailboxProvisioner
from gorbusha.features.mail.infrastructure.connections import MailboxTransport
from gorbusha.features.mail.infrastructure.records import Mailbox
from gorbusha.features.mail.infrastructure.timeweb import MailProviderRefusedError, TimewebMail
from gorbusha.features.mail.settings import TimewebMailSettings
from gorbusha.features.workspaces.contracts.mailboxes import MailboxRequest
from tests.features.orders.test_send import seed
from tests.harness.database_access import DatabaseAccess


def settings() -> TimewebMailSettings:
    return TimewebMailSettings(
        timeweb_token=SecretStr("test-token"), timeweb_mail_domain="x-trajectory.ru"
    )


def keys() -> FernetKeyRing:
    return FernetKeyRing(SecretStr(Fernet.generate_key().decode()))


async def test_a_new_account_gets_a_connected_mailbox_once(db: DatabaseAccess) -> None:
    store, user, _ = await seed(db)
    seen: dict[str, Any] = {}
    opened: list[MailboxTransport] = []
    ring = keys()

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(404, json={})
        seen["path"] = request.url.path
        seen["body"] = json.loads(request.content)
        return httpx.Response(201, json={})

    async def check(target: MailboxTransport) -> None:
        opened.append(target)

    async with httpx.AsyncClient(
        base_url="https://api.timeweb.cloud", transport=httpx.MockTransport(handler)
    ) as client:
        mailboxes = MailboxProvisioner(db.transactions, settings(), ring, client, check)
        outcome = await mailboxes.provision(MailboxRequest(store, user, "acme", "Acme", "supplier"))
        facts = await mailboxes.facts(store)

    assert outcome == MailboxOutcome("acme@x-trajectory.ru", "ready", None)
    assert seen["path"] == "/api/v2/mail/domains/x-trajectory.ru"
    assert seen["body"]["login"] == "acme"
    assert facts is not None
    assert (facts.address, facts.status, facts.last_error) == (
        "acme@x-trajectory.ru",
        "ready",
        None,
    )
    assert opened[0].address == "acme@x-trajectory.ru"
    assert opened[0].password == seen["body"]["password"]

    async with db.transactions.begin(TenancyScope(org_id=store)) as session:
        row = await session.scalar(select(Mailbox).where(Mailbox.org_id == store))
    assert row is not None
    assert ring.decrypt(row.password_ciphertext) == opened[0].password


async def test_a_refused_provider_leaves_a_retryable_failed_row(db: DatabaseAccess) -> None:
    store, user, _ = await seed(db)

    async def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"message": "no"})

    async with httpx.AsyncClient(
        base_url="https://api.timeweb.cloud", transport=httpx.MockTransport(handler)
    ) as client:
        mailboxes = MailboxProvisioner(db.transactions, settings(), keys(), client)
        await mailboxes.provision(MailboxRequest(store, user, "acme", "Acme", "supplier"))
        facts = await mailboxes.facts(store)

    assert facts is not None
    assert (facts.status, facts.last_error) == ("failed", "provider_refused")


async def test_the_admins_name_is_used_as_it_is(db: DatabaseAccess) -> None:
    store, user, _ = await seed(db)
    created: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(404, json={})
        created.append(json.loads(request.content)["login"])
        return httpx.Response(201, json={})

    async def check(target: MailboxTransport) -> None:
        del target

    async with httpx.AsyncClient(
        base_url="https://api.timeweb.cloud", transport=httpx.MockTransport(handler)
    ) as client:
        mailboxes = MailboxProvisioner(db.transactions, settings(), keys(), client, check)
        outcome = await mailboxes.provision(
            MailboxRequest(store, user, "acme", "Acme", "store", local_part="sales.acme")
        )

    assert created == ["sales.acme"]
    assert outcome == MailboxOutcome("sales.acme@x-trajectory.ru", "ready", None)


@pytest.mark.parametrize(
    "case",
    [
        ("sales", 404, None),
        ("sales", 200, "mailbox_taken"),
        ("sales", 401, "provider_refused"),
        ("postmaster", 404, "mailbox_reserved"),
        ("-sales", 404, "mailbox_invalid"),
        ("a..b", 404, "mailbox_invalid"),
    ],
)
async def test_a_chosen_name_is_vetted(
    db: DatabaseAccess, case: tuple[str, int, str | None]
) -> None:
    name, answer, problem = case

    def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(answer, json={})

    async with httpx.AsyncClient(
        base_url="https://api.timeweb.cloud", transport=httpx.MockTransport(handler)
    ) as client:
        mailboxes = MailboxProvisioner(db.transactions, settings(), keys(), client)
        assert await mailboxes.vet(name) == problem


async def test_without_a_provider_no_name_passes(db: DatabaseAccess) -> None:
    async with httpx.AsyncClient() as client:
        mailboxes = MailboxProvisioner(db.transactions, TimewebMailSettings(), keys(), client)
        assert await mailboxes.vet("sales") == "provider_unavailable"


async def test_a_mailbox_the_provider_lost_is_reported_as_missing() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"error_code": "mail_not_found"})

    async with httpx.AsyncClient(
        base_url="https://api.timeweb.cloud", transport=httpx.MockTransport(handler)
    ) as client:
        with pytest.raises(MailProviderRefusedError) as refused:
            await TimewebMail(client, "token", "gorbusha.tech").set_password("khamza", "secret")

    assert refused.value.code == "mailbox_missing"


async def test_a_name_the_provider_holds_without_a_mailbox_is_unavailable() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.method == "POST":
            return httpx.Response(409, json={"error_code": "mail_exists", "message": "exists"})
        return httpx.Response(404, json={"error_code": "mail_not_found"})

    async with httpx.AsyncClient(
        base_url="https://api.timeweb.cloud", transport=httpx.MockTransport(handler)
    ) as client:
        with pytest.raises(MailProviderRefusedError) as refused:
            await TimewebMail(client, "token", "gorbusha.tech").create("khamza", "secret", "Shop")

    assert refused.value.code == "mailbox_name_unavailable"


async def test_an_empty_provider_balance_is_named_not_taken_for_an_existing_mailbox() -> None:
    calls: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request.method)
        if request.method == "POST":
            return httpx.Response(409, json={"error_code": "no_money", "message": "No money"})
        return httpx.Response(404, json={"error_code": "mail_not_found"})

    async with httpx.AsyncClient(
        base_url="https://api.timeweb.cloud", transport=httpx.MockTransport(handler)
    ) as client:
        with pytest.raises(MailProviderRefusedError) as refused:
            await TimewebMail(client, "token", "gorbusha.tech").create("khamza", "secret", "Shop")

    assert refused.value.code == "provider_no_funds"
    assert calls == ["GET", "POST"]
