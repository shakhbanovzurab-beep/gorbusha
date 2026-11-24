"""The account mailbox is made once, connected and retryable (G8.11)."""

import json
from typing import Any

import httpx
from cryptography.fernet import Fernet
from pydantic import SecretStr
from sqlalchemy import select

from gorbusha.core.crypto.key_ring import FernetKeyRing
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.mail.application.provisioning import MailboxProvisioner
from gorbusha.features.mail.contracts import MailboxRequest
from gorbusha.features.mail.infrastructure.connections import MailboxTransport
from gorbusha.features.mail.infrastructure.records import Mailbox
from gorbusha.features.mail.settings import TimewebMailSettings
from tests.features.orders.test_send import seed
from tests.harness.database_access import DatabaseAccess


def settings() -> TimewebMailSettings:
    return TimewebMailSettings(
        timeweb_token=SecretStr("test-token"), timeweb_mail_domain="x-trajectory.ru"
    )


def keys() -> FernetKeyRing:
    return FernetKeyRing(SecretStr(Fernet.generate_key().decode()))


async def test_a_new_account_gets_a_connected_mailbox_once(homes: DatabaseAccess) -> None:
    store, user, _ = await seed(homes)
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
        base_url="https://timeweb.cloud", transport=httpx.MockTransport(handler)
    ) as client:
        mailboxes = MailboxProvisioner(homes.transactions, settings(), ring, client, check)
        await mailboxes.provision(MailboxRequest(Home.RU, store, user, "acme", "Acme", "supplier"))
        facts = await mailboxes.facts(Home.RU, store)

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

    async with homes.transactions.begin(TenancyScope(Home.RU, org_id=store)) as session:
        row = await session.scalar(select(Mailbox).where(Mailbox.org_id == store))
    assert row is not None
    assert ring.decrypt(row.password_ciphertext) == opened[0].password


async def test_a_refused_provider_leaves_a_retryable_failed_row(homes: DatabaseAccess) -> None:
    store, user, _ = await seed(homes)

    async def handler(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(401, json={"message": "no"})

    async with httpx.AsyncClient(
        base_url="https://timeweb.cloud", transport=httpx.MockTransport(handler)
    ) as client:
        mailboxes = MailboxProvisioner(homes.transactions, settings(), keys(), client)
        await mailboxes.provision(MailboxRequest(Home.RU, store, user, "acme", "Acme", "supplier"))
        facts = await mailboxes.facts(Home.RU, store)

    assert facts is not None
    assert (facts.status, facts.last_error) == ("failed", "provider_refused")
