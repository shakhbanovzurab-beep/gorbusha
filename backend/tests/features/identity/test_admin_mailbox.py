"""The admin names the account's mailbox; it is checked first, then made and connected."""

from dataclasses import dataclass, field

import pytest
from redis.asyncio import Redis

from gorbusha.features.identity.contracts.account_opening import MailboxOutcome
from gorbusha.features.workspaces.contracts.mailboxes import MailboxRequest
from tests.features.identity.account_bench import BenchOptions, account_bench
from tests.features.identity.admin_bench import sign_in_admin
from tests.harness.connections import fetch_rows
from tests.harness.database_access import DatabaseAccess
from tests.harness.run_slot import RunSlot

DOMAIN = "gorbusha.tech"


@dataclass
class Mailboxes:
    """The mail slice as identity sees it: answers `vet` with a fixed problem, records requests."""

    problem: str | None = None
    requests: list[MailboxRequest] = field(default_factory=list)

    async def vet(self, local_part: str) -> str | None:
        del local_part
        return self.problem

    async def provision(self, request: MailboxRequest) -> MailboxOutcome:
        self.requests.append(request)
        return MailboxOutcome(f"{request.local_part}@{DOMAIN}", "ready", None)


def opening(mailbox: str) -> dict[str, object]:
    """A supplier's form with a chosen mailbox name."""
    return {
        "kind": "supplier", "email": "mailbox.owner@example.com", "password": "a mailbox password",
        "full_name": "Анна Сидорова", "company_name": "ТехноСнаб", "mailbox": mailbox,
    }  # fmt: skip


async def test_the_chosen_mailbox_is_made_and_reported(
    db: DatabaseAccess, valkey: Redis, redis_cache: Redis
) -> None:
    boxes = Mailboxes()
    options = BenchOptions(create_account=True, mailboxes=boxes)
    async with account_bench(db.transactions, valkey, redis_cache, options) as bench:
        await sign_in_admin(bench.http)
        opened = await bench.http.post("/v1/admin/accounts", json=opening("Sales.Techno"))

    assert opened.status_code == 201, opened.text
    assert opened.json()["mailbox"] == {
        "address": "sales.techno@gorbusha.tech",
        "status": "ready",
        "error": None,
    }
    assert [request.local_part for request in boxes.requests] == ["sales.techno"]


@pytest.mark.parametrize(
    "case",
    [
        ("mailbox_taken", 409, "mailbox_taken"),
        ("mailbox_reserved", 422, "mailbox_reserved"),
        ("provider_unreachable", 503, "mailbox_provider_unavailable"),
    ],
)
async def test_an_unusable_mailbox_refuses_the_form_before_anything_is_written(
    db: DatabaseAccess,
    run_slot: RunSlot,
    valkey: Redis,
    redis_cache: Redis,
    case: tuple[str, int, str],
) -> None:
    problem, status, code = case
    boxes = Mailboxes(problem=problem)
    options = BenchOptions(create_account=True, mailboxes=boxes)
    async with account_bench(db.transactions, valkey, redis_cache, options) as bench:
        await sign_in_admin(bench.http)
        refused = await bench.http.post("/v1/admin/accounts", json=opening("sales"))

    assert (refused.status_code, refused.json()["error"]["code"]) == (status, code)
    assert boxes.requests == []
    connection = run_slot.claimed.connection
    assert await fetch_rows(connection, "SELECT id FROM organizations") == []
    assert await fetch_rows(connection, "SELECT id FROM users") == []


async def test_a_name_outside_the_address_alphabet_is_refused(
    db: DatabaseAccess, valkey: Redis, redis_cache: Redis
) -> None:
    boxes = Mailboxes()
    options = BenchOptions(create_account=True, mailboxes=boxes)
    async with account_bench(db.transactions, valkey, redis_cache, options) as bench:
        await sign_in_admin(bench.http)
        refused = await bench.http.post("/v1/admin/accounts", json=opening("продажи"))

    assert refused.status_code == 422
    assert boxes.requests == []
