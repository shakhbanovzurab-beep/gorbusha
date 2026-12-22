"""The messenger's sync and relay routes over HTTP (ADR 0112)."""

import uuid
from collections.abc import AsyncIterator
from typing import cast

import httpx
import pytest
import pytest_asyncio

from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.contracts import AUTHENTICATOR
from gorbusha.features.meetings.contracts.relay_servers import RELAY_SERVERS, RelayAccess
from gorbusha.features.messaging.application.message_changes import MessageChanges
from gorbusha.features.messaging.channels.http.calls import build_calls_router
from gorbusha.features.messaging.channels.http.changes import build_changes_router
from gorbusha.features.messaging.channels.http.conversations import build_conversations_router
from gorbusha.features.workspaces.contracts import ACCOUNT_READER, AccountReader
from tests.core.web.probe_app import build_probe_app, client_of
from tests.features.billing.people_bench import BearerOfTheTest
from tests.features.messaging.bench import Messaging
from tests.features.messaging.test_sync import sides, text

ACCESS = RelayAccess(
    stun_urls=("stun:turn.local:3478",),
    turn_urls=("turn:turn.local:3478?transport=udp",),
    username="name",
    credential="word",
    expires_in=3600,
)


class Relay:
    """A relay whose access a test turns off."""

    def __init__(self) -> None:
        self.access: RelayAccess | None = ACCESS

    def issue(self, user_id: uuid.UUID) -> RelayAccess | None:
        del user_id
        return self.access


@pytest.fixture
def relay() -> Relay:
    return Relay()


@pytest_asyncio.fixture
async def http(messaging: Messaging, relay: Relay) -> AsyncIterator[httpx.AsyncClient]:
    transactions, ports = messaging.db.transactions, messaging.ports
    calling = PortDirectory()
    calling.install(
        [
            AUTHENTICATOR.bind(BearerOfTheTest()),
            ACCOUNT_READER.bind(cast("AccountReader", messaging.accounts)),
            RELAY_SERVERS.bind(relay),
        ]
    )
    routers = (
        build_conversations_router(messaging.conversations, transactions, ports),
        build_changes_router(MessageChanges(messaging.parts), transactions, ports),
        build_calls_router(transactions, calling),
    )
    async with client_of(build_probe_app(extra=routers).app) as client:
        yield client


async def test_a_returning_client_reads_only_what_changed(
    messaging: Messaging, http: httpx.AsyncClient
) -> None:
    store, supplier, conversation = await sides(messaging)
    messaging.accounts.join(supplier.user_id, supplier.org_id)
    headers = {"Authorization": f"Bearer person:{supplier.user_id}"}
    path = f"/v1/conversations/{conversation}/messages/changes"
    kept = await messaging.messages.send(store, conversation, text("a"))
    gone = await messaging.messages.send(store, conversation, text("b"))
    seen = (await http.get(path, params={"after_revision": 0}, headers=headers)).json()
    await messaging.messages.edit(store, conversation, kept.id, "a2")
    await messaging.messages.delete(store, conversation, [gone.id])

    missed = await http.get(path, params={"after_revision": seen["revision"]}, headers=headers)
    nobody = await http.get(path, params={"after_revision": 0})
    foreign = await http.get(
        f"/v1/conversations/{uuid.uuid4()}/messages/changes",
        params={"after_revision": 0},
        headers=headers,
    )
    listed = (await http.get("/v1/conversations", headers=headers)).json()

    assert [item["body"]["text"] for item in seen["items"]] == ["a", "b"]
    body = missed.json()
    assert [item["body"]["text"] for item in body["items"]] == ["a2"]
    assert (body["deleted"], body["more"]) == ([str(gone.id)], False)
    assert listed["items"][0]["revision"] == body["revision"]
    assert listed["next_cursor"] is None
    assert (nobody.status_code, foreign.status_code) == (401, 404)


async def test_the_relay_is_for_members_and_is_never_cached(
    messaging: Messaging, http: httpx.AsyncClient, relay: Relay
) -> None:
    store, _, _ = await sides(messaging)
    messaging.accounts.join(store.user_id, store.org_id)
    headers = {"Authorization": f"Bearer person:{store.user_id}"}
    granted = await http.get("/v1/calls/ice-servers", headers=headers)
    nobody = await http.get("/v1/calls/ice-servers")
    relay.access = None
    absent = await http.get("/v1/calls/ice-servers", headers=headers)

    assert granted.headers["cache-control"] == "no-store"
    assert granted.json() == {
        "ice_servers": [
            {"urls": ["stun:turn.local:3478"], "username": None, "credential": None},
            {
                "urls": ["turn:turn.local:3478?transport=udp"],
                "username": "name",
                "credential": "word",
            },
        ],
        "expires_in": 3600,
    }
    assert nobody.status_code == 401
    assert absent.json() == {"ice_servers": [], "expires_in": 0}
