"""Invoice links: a snapshot opens by its token for three days, then it is gone."""

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime
from urllib.parse import urlsplit

import pytest_asyncio
from prometheus_client import CollectorRegistry
from redis.asyncio import Redis

from gorbusha.core.config.roles import ProcessRole
from gorbusha.core.kv.metrics import KeyValueMetrics
from gorbusha.core.kv.rate_limits import RateLimiter
from gorbusha.features.invoices.application.links import InvoiceLinkStore
from gorbusha.features.invoices.channels.http.public import build_public_router
from gorbusha.features.invoices.contracts import InvoiceSubject, SharedInvoice
from gorbusha.features.invoices.domain.links import LINK_LIFETIME, clean_filename
from tests.core.storage.adapters import slot_storage
from tests.core.web.probe_app import build_probe_app, client_of
from tests.harness.connections import fetch_value
from tests.harness.database_access import (
    DatabaseAccess,
    ProcessShape,
    open_database_access,
    slot_url,
)
from tests.harness.run_slot import RunSlot
from tests.harness.shared_services import SlotBucket

BASE = "https://gorbusha.test"
PDF = b"%PDF-1.7\n% invoice\n%%EOF"
EXPIRE = (
    "UPDATE invoice_links SET created_at = now() - interval '4 days',"
    " expires_at = now() - interval '1 day'"
)


@pytest_asyncio.fixture
async def workers(run_slot: RunSlot) -> AsyncIterator[DatabaseAccess]:
    """A worker's database access: the sweep runs there."""
    async with open_database_access(
        slot_url(run_slot), ProcessShape(role=ProcessRole.WORKERS)
    ) as access:
        await access.gate.verify_at_start()
        yield access


def invoice(org: uuid.UUID, user: uuid.UUID) -> SharedInvoice:
    return SharedInvoice(
        org_id=org,
        user_id=user,
        subject=InvoiceSubject.ORDER,
        subject_id=uuid.uuid4(),
        filename="Накладная ЗК-0042.pdf",
        pdf=PDF,
    )


class RecordingShortener:
    """Answers a fixed short link, or none, and remembers what it was asked."""

    def __init__(self, answer: str | None = "https://clck.ru/3Abc") -> None:
        self.answer = answer
        self.asked: list[str] = []

    async def shorten(self, url: str) -> str | None:
        self.asked.append(url)
        return self.answer


def token_of(url: str) -> str:
    return urlsplit(url).path.rsplit("/", 1)[-1]


async def test_a_link_opens_its_snapshot_for_three_days_and_is_swept_after(
    db: DatabaseAccess, workers: DatabaseAccess, run_slot: RunSlot, bucket: SlotBucket
) -> None:
    objects = slot_storage(bucket).objects
    links = InvoiceLinkStore(db.transactions, objects, BASE, RecordingShortener())
    before = datetime.now(UTC)

    published = await links.publish(invoice(uuid.uuid4(), uuid.uuid4()))
    opened = await links.open(token_of(published.url))
    stranger = await links.open("x" * 43)

    assert published.url.startswith(f"{BASE}/v1/invoices/")
    assert before + LINK_LIFETIME <= published.expires_at <= datetime.now(UTC) + LINK_LIFETIME
    assert opened is not None
    assert (opened.filename, opened.pdf) == ("Накладная ЗК-0042.pdf", PDF)
    assert stranger is None

    connection = run_slot.claimed.connection
    key = str(await fetch_value(connection, "SELECT object_key FROM invoice_links"))
    await connection.execute(EXPIRE)
    assert await links.open(token_of(published.url)) is None
    assert (
        await InvoiceLinkStore(workers.transactions, objects, BASE, RecordingShortener()).purge()
        == 1
    )
    assert await fetch_value(connection, "SELECT count(*) FROM invoice_links") == 0
    assert await objects.head(key) is None


async def test_the_public_route_answers_the_pdf_or_the_unavailable_page(
    db: DatabaseAccess, run_slot: RunSlot, bucket: SlotBucket, valkey: Redis
) -> None:
    del run_slot
    links = InvoiceLinkStore(
        db.transactions, slot_storage(bucket).objects, BASE, RecordingShortener()
    )
    limiter = RateLimiter(valkey, KeyValueMetrics(CollectorRegistry()))
    published = await links.publish(invoice(uuid.uuid4(), uuid.uuid4()))
    router = build_public_router(links, limiter, BASE)

    async with client_of(build_probe_app(extra=(router,)).app) as http:
        found = await http.get(f"/v1/invoices/{token_of(published.url)}")
        missing = await http.get(f"/v1/invoices/{'y' * 43}")

    assert found.status_code == 200
    assert found.headers["content-type"] == "application/pdf"
    assert found.headers["content-disposition"].startswith("inline;")
    assert found.content == PDF
    assert missing.status_code == 303
    assert missing.headers["location"] == f"{BASE}/app/invoice-unavailable"


async def test_a_link_is_shortened_only_when_asked_and_falls_back_to_none(
    db: DatabaseAccess, run_slot: RunSlot, bucket: SlotBucket
) -> None:
    del run_slot
    objects = slot_storage(bucket).objects
    shortener = RecordingShortener()
    links = InvoiceLinkStore(db.transactions, objects, BASE, shortener)
    org, user = uuid.uuid4(), uuid.uuid4()

    plain = await links.publish(invoice(org, user))
    shared = await links.publish(invoice(org, user), shorten=True)
    shortener.answer = None
    unavailable = await links.publish(invoice(org, user), shorten=True)

    assert plain.short_url is None
    assert shared.short_url == "https://clck.ru/3Abc"
    assert unavailable.short_url is None
    assert shortener.asked == [shared.url, unavailable.url]
    assert await links.open(token_of(shared.url)) is not None


def test_a_filename_is_never_empty_or_a_path() -> None:
    assert clean_filename("") == "Накладная.pdf"
    assert clean_filename("../../etc/passwd") == ".. .. etc passwd.pdf"
    assert clean_filename("Накладная 7.PDF") == "Накладная 7.PDF"
