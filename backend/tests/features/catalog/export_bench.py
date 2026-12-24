"""An export job's surroundings: a bucket in memory, a task sender and a seeded catalogue."""

import uuid
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from decimal import Decimal

from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.storage.port import Disposition, ObjectInfo, PresignedRequest
from gorbusha.core.tasks.declaration import TaskDeclaration
from gorbusha.core.tasks.payloads import TaskPayload
from gorbusha.features.catalog.application.catalog_facts import BestOfferFacts, CatalogRowFacts
from gorbusha.features.catalog.application.tasks import BuildExportPayload
from gorbusha.features.catalog.domain.imports import ParsedRow, ParseResult
from gorbusha.features.catalog.domain.places import OfferPlace, PlaceKind
from gorbusha.features.catalog.infrastructure.records import PriceList, PriceListImport, Vendor
from gorbusha.features.workspaces.infrastructure.organization_records import (
    Membership,
    Organization,
)
from tests.features.catalog.intake_bench import catalog_writer
from tests.harness.database_access import DatabaseAccess


class Storage:
    """A bucket in memory."""

    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}

    async def put(self, key: str, body: bytes, *, content_type: str) -> ObjectInfo:
        del content_type
        self.files[key] = body
        return ObjectInfo(key, len(body), "etag", datetime.now(UTC))

    async def presign_get(
        self,
        key: str,
        *,
        filename: str,
        disposition: Disposition,
        content_type: str | None = None,
    ) -> PresignedRequest:
        del filename, disposition, content_type
        return PresignedRequest(
            method="GET",
            url=f"https://bucket.example/{key}",
            headers={},
            expires_at=datetime.now(UTC) + timedelta(minutes=15),
        )

    async def list_objects(self, prefix: str) -> AsyncIterator[ObjectInfo]:
        for key, body in list(self.files.items()):
            if key.startswith(prefix):
                yield ObjectInfo(key, len(body), "etag", datetime.now(UTC))

    async def delete_many(self, keys: list[str]) -> None:
        for key in keys:
            self.files.pop(key, None)


class Tasks:
    def __init__(self) -> None:
        self.payloads: list[BuildExportPayload] = []

    async def send[P: TaskPayload](self, task: TaskDeclaration[P], payload: P) -> str:
        assert task.name == "catalog.build_export"
        assert isinstance(payload, BuildExportPayload)
        self.payloads.append(payload)
        return "task-1"


def row(  # noqa: PLR0913, PLR0917 — one argument per parsed column of the fixture
    name: str, brand: str, price: str, sku: str, stock: int, country: str | None = None
) -> ParsedRow:
    return ParsedRow(
        row=2,
        name=name,
        brand=brand,
        sku=sku,
        price=Decimal(price),
        stock=stock,
        currency="RUB",
        storage=None,
        place=None if country is None else OfferPlace(PlaceKind.COUNTRY, code=country),
    )


async def seed(db: DatabaseAccess, *rows: ParsedRow) -> tuple[uuid.UUID, uuid.UUID]:
    org, user, vendor, price_id = uuid.uuid4(), uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    async with db.transactions.begin(TenancyScope(user, org)) as session:
        session.add(
            Organization(
                id=org,
                slug=f"export-{org.hex[:8]}",
                name="Export",
                kind="supplier",
                created_by=user,
            )
        )
        await session.flush()
        session.add(
            Membership(
                id=uuid.uuid4(),
                org_id=org,
                user_id=user,
                role="owner",
                job_title="head",
            )
        )
        session.add(Vendor(id=vendor, org_id=org, name="Vendor", normalized_name="vendor"))
        await session.flush()
        session.add(
            PriceList(
                id=price_id,
                org_id=org,
                vendor_id=vendor,
                kind="price",
                file_name="price.csv",
                file_key=str(price_id),
                file_size=10,
                status="processing",
                uploaded_at=datetime.now(UTC),
            )
        )
        session.add(
            PriceListImport(
                id=uuid.uuid4(), org_id=org, price_list_id=price_id, status="processing"
            )
        )
    await catalog_writer(db.transactions)._write(
        org,
        price_id,
        ParseResult(
            rows
            or (
                row("iPhone 15", "Apple", "1000", "IPHONE", 5, "IN"),
                row("AirPods Pro", "Apple", "200", "AIRPODS", 10, "US"),
            ),
            (),
        ),
    )
    return user, org


async def only_file(storage: Storage) -> str:
    [body] = storage.files.values()
    return body.decode("utf-8-sig")


def await_rows() -> tuple[CatalogRowFacts, ...]:
    return (
        CatalogRowFacts(
            key="Apple|iphone 15",
            name="iPhone 15",
            brand="Apple",
            storage=None,
            color=None,
            category="phones",
            preferred_price_list_id=None,
            preferred_place=None,
            country_preferences={},
            offers_count=1,
            overlap_vendors=1,
            best_offer=BestOfferFacts(
                id=uuid.uuid4(),
                price_list_id=uuid.uuid4(),
                vendor_id=uuid.uuid4(),
                vendor="Vendor",
                country=None,
                category_emoji=None,
                place_key="none",
                price=Decimal("1000"),
                stock=5,
                sku="IPHONE",
                uploaded_at=datetime.now(UTC),
            ),
            purchase=Decimal("1000"),
            sale=Decimal("1200"),
            margin=Decimal("200"),
            margin_percent=Decimal("20"),
            markup_kind="percent",
            markup_value=Decimal("20"),
            markup_source="none",
            stock=5,
            updated_at=datetime.now(UTC),
        ),
    )
