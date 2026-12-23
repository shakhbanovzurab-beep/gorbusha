"""The store assortment routes: the bought goods and manual items (G11.1)."""

from http import HTTPStatus
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, Query, Response

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.inventory.application.assortment import AssortmentFilters, AssortmentPage
from gorbusha.features.inventory.application.imports import StoreProductImports
from gorbusha.features.inventory.application.products import PurchaseSettings, StoreProducts
from gorbusha.features.inventory.channels.http.access import (
    StoreAccess,
    StoreDependency,
    require_store,
)
from gorbusha.features.inventory.channels.http.bulk_schemas import (
    BulkDeleteIn,
    BulkEditIn,
    BulkResultOut,
    bulk_edit_of,
    bulk_targets,
)
from gorbusha.features.inventory.channels.http.price_list_schemas import (
    StorePriceListDetailOut,
    StorePriceListList,
    StorePriceListOut,
    StorePriceListUploadIn,
    price_list_out,
    price_list_product_out,
)
from gorbusha.features.inventory.channels.http.product_schemas import (
    ManualIn,
    ProductPatchIn,
    ProductsQueryIn,
    PurchaseSettingsIn,
    StoreImportIn,
    StoreImportOut,
    StoreImportProblemOut,
    StoreProductList,
    StoreProductOut,
    StoreProductTotals,
    facts_out,
    item_out,
)
from gorbusha.features.inventory.infrastructure.import_jobs import ImportJob


def build_products_router(
    products: StoreProducts,
    imports: StoreProductImports,
    transactions: Transactions,
    ports: PortDirectory,
) -> APIRouter:
    """The store's bought goods, manual items and their settings."""
    router = APIRouter(prefix="/v1/store/products", tags=["inventory"])
    dependency = require_store(transactions, ports)
    _import_routes(router, imports, dependency)
    _price_list_routes(router, imports, dependency)
    _bulk_routes(router, products, dependency)
    _product_routes(router, products, dependency)
    return router


def _import_routes(
    router: APIRouter, imports: StoreProductImports, dependency: StoreDependency
) -> None:
    @router.post("/import", status_code=HTTPStatus.ACCEPTED)
    async def import_products(
        access: Annotated[StoreAccess, Depends(dependency)], body: StoreImportIn
    ) -> StoreImportOut:
        """Start reading the store's uploaded price list into manual products."""
        job = await imports.start(
            access.account_id, access.user_id, body.upload_id, replace=body.replace
        )
        return import_out(job)

    @router.get("/imports/{job_id}")
    async def import_status(
        access: Annotated[StoreAccess, Depends(dependency)], job_id: UUID
    ) -> StoreImportOut:
        """How far the price-list import got; its counts and skipped rows once done."""
        return import_out(await imports.job(access.account_id, job_id))


def import_out(job: ImportJob) -> StoreImportOut:
    """The contract's view of an import job."""
    return StoreImportOut(
        id=job.id,
        status=job.status,
        created=job.created,
        updated=job.updated,
        removed=job.removed,
        skipped=job.skipped,
        problems=[
            StoreImportProblemOut(sheet=item.sheet, row=item.row, code=item.code)
            for item in job.problems
        ],
        error=job.error,
    )


def _price_list_routes(
    router: APIRouter, imports: StoreProductImports, dependency: StoreDependency
) -> None:
    @router.get("/price-lists")
    async def list_price_lists(
        access: Annotated[StoreAccess, Depends(dependency)],
    ) -> StorePriceListList:
        """The store's uploaded price lists, newest first."""
        found = await imports.list_price_lists(access.account_id)
        return StorePriceListList(items=[price_list_out(item) for item in found])

    @router.get("/price-lists/{price_list_id}")
    async def read_price_list(
        access: Annotated[StoreAccess, Depends(dependency)], price_list_id: UUID
    ) -> StorePriceListDetailOut:
        """One stored price list with the products it links."""
        detail = await imports.read_price_list(access.account_id, price_list_id)
        return StorePriceListDetailOut(
            price_list=price_list_out(detail.price_list),
            products=[price_list_product_out(item) for item in detail.products],
        )

    @router.post("/price-lists", status_code=HTTPStatus.ACCEPTED)
    async def create_price_list(
        access: Annotated[StoreAccess, Depends(dependency)], body: StorePriceListUploadIn
    ) -> StorePriceListOut:
        """Store an uploaded price list and queue its import."""
        facts = await imports.create_price_list(access.account_id, access.user_id, body.upload_id)
        return price_list_out(facts)

    @router.put("/price-lists/{price_list_id}/file", status_code=HTTPStatus.ACCEPTED)
    async def replace_price_list(
        access: Annotated[StoreAccess, Depends(dependency)],
        price_list_id: UUID,
        body: StorePriceListUploadIn,
    ) -> StorePriceListOut:
        """Replace the price list's file and queue the replacement import."""
        facts = await imports.replace_price_list_file(
            access.account_id, access.user_id, price_list_id, body.upload_id
        )
        return price_list_out(facts)

    @router.delete("/price-lists/{price_list_id}", status_code=HTTPStatus.NO_CONTENT)
    async def delete_price_list(
        access: Annotated[StoreAccess, Depends(dependency)], price_list_id: UUID
    ) -> Response:
        """Remove the price list and the manual goods no other list links."""
        await imports.delete_price_list(access.account_id, price_list_id)
        return Response(status_code=HTTPStatus.NO_CONTENT)


def _bulk_routes(router: APIRouter, products: StoreProducts, dependency: StoreDependency) -> None:
    @router.post("/bulk")
    async def bulk_edit(
        access: Annotated[StoreAccess, Depends(dependency)], body: BulkEditIn
    ) -> BulkResultOut:
        """Change prices, stock or category of several selected products at once."""
        updated = await products.bulk_update(
            access.account_id, bulk_targets(body.targets), bulk_edit_of(body)
        )
        return BulkResultOut(updated=updated)

    @router.post("/bulk/delete")
    async def bulk_delete(
        access: Annotated[StoreAccess, Depends(dependency)], body: BulkDeleteIn
    ) -> BulkResultOut:
        """Remove the settings of several selected products at once."""
        deleted = await products.bulk_delete(access.account_id, bulk_targets(body.targets))
        return BulkResultOut(deleted=deleted)


def _page_out(page: AssortmentPage) -> StoreProductList:
    """The contract's view of one page of the assortment."""
    return StoreProductList(
        items=[item_out(item) for item in page.items],
        next_cursor=page.next_cursor,
        totals=StoreProductTotals(
            count=page.totals.count,
            units=page.totals.units,
            supply_units=page.totals.supply_units,
            purchase_value=page.totals.purchase_value,
            retail_value=page.totals.retail_value,
        ),
        total_count=page.total_count,
    )


def _product_routes(
    router: APIRouter, products: StoreProducts, dependency: StoreDependency
) -> None:
    @router.get("")
    async def list_products(
        access: Annotated[StoreAccess, Depends(dependency)],
        query: Annotated[ProductsQueryIn, Query()],
    ) -> StoreProductList:
        """The store's assortment, filtered by text, stock state and category."""
        page = await products.list(
            access.account_id,
            AssortmentFilters(
                query=query.q,
                stock=query.stock,
                category=query.category,
                origin=query.origin,
                limit=query.limit,
                cursor=query.cursor,
            ),
        )
        return _page_out(page)

    @router.post("", status_code=HTTPStatus.CREATED)
    async def create_manual(
        access: Annotated[StoreAccess, Depends(dependency)], body: ManualIn
    ) -> StoreProductOut:
        """Add an item the store did not buy on the platform."""
        facts = await products.create_manual(access.account_id, body.draft())
        return facts_out(facts)

    @router.put("/purchases/{product_id}", status_code=HTTPStatus.NO_CONTENT)
    async def set_purchase_settings(
        access: Annotated[StoreAccess, Depends(dependency)],
        product_id: UUID,
        body: PurchaseSettingsIn,
    ) -> None:
        """Set the retail price and stock correction for a bought product."""
        await products.set_purchase_settings(
            access.account_id,
            product_id,
            PurchaseSettings(
                retail_price=body.retail_price,
                stock_adjustment=body.stock_adjustment,
                category=body.category or "",
            ),
        )

    @router.delete("/purchases/{product_id}", status_code=HTTPStatus.NO_CONTENT)
    async def hide_purchase(
        access: Annotated[StoreAccess, Depends(dependency)], product_id: UUID
    ) -> None:
        """Remove a bought product from the store's assortment; order history stays."""
        await products.hide_purchase(access.account_id, product_id)

    @router.patch("/{product_id}", status_code=HTTPStatus.NO_CONTENT)
    async def update_product(
        access: Annotated[StoreAccess, Depends(dependency)],
        product_id: UUID,
        body: ProductPatchIn,
    ) -> None:
        """Change a manual item or a bought product's settings."""
        await products.update(access.account_id, product_id, body.patch())

    @router.delete("/{product_id}", status_code=HTTPStatus.NO_CONTENT)
    async def delete_product(
        access: Annotated[StoreAccess, Depends(dependency)], product_id: UUID
    ) -> None:
        """Delete a manual item or clear a bought product's settings."""
        await products.delete(access.account_id, product_id)
