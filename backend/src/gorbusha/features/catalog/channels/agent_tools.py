"""Leo's `catalog` toolset: the account's products and the market (G8.7).

One read over the products the account trades: a supplier's own catalogue, or the market a
store buys from. The account is the thread's, never an id the model names, so a question
asked in one account never reads another's rows.
"""

from datetime import timedelta
from decimal import Decimal
from typing import Final, Literal, cast
from uuid import UUID

from pydantic import BaseModel, Field, JsonValue

from gorbusha.core.agent_tools.bindings import AgentTool, ReadTool
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import ToolErrorCode, ToolResult
from gorbusha.core.agent_tools.spec import ToolEffect, ToolSpec
from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.pagination.page import PageRequest
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.agent.domain.client_tools import SQL
from gorbusha.features.catalog.application.catalog_query import CatalogFilters
from gorbusha.features.catalog.application.catalog_reads import CatalogReads
from gorbusha.features.catalog.application.market_query import MarketFilters
from gorbusha.features.catalog.application.market_reads import MarketReads
from gorbusha.features.catalog.application.sql_query import SqlRunner
from gorbusha.features.catalog.application.vendors import Vendors
from gorbusha.features.catalog.channels.agent_match import MATCH, match_tool
from gorbusha.features.catalog.channels.agent_product import PRODUCT, product_tool
from gorbusha.features.workspaces.contracts import ACCOUNT_READER, AccountKind

TOOLSET: Final = "catalog"
BUDGET: Final = 4_000


class Strict(BaseModel):
    """Arguments the model sends: a field the schema lacks is refused."""

    model_config = {"extra": "forbid"}


class SearchProducts(Strict):
    """Which products to find."""

    query: str = Field(
        min_length=1, max_length=120, description="Words of a product's name, brand or SKU."
    )
    limit: int = Field(default=10, ge=1, le=20, description="How many products to return.")


class SuppliersArgs(Strict):
    query: str | None = Field(
        default=None, max_length=120, description="Words of a supplier's or vendor's name."
    )
    limit: int = Field(default=20, ge=1, le=50, description="How many suppliers to return.")


class SupplierItem(BaseModel):
    id: UUID = Field(description="The supplier's or vendor's id.")
    name: str = Field(description="Its name.")
    products: int = Field(description="How many products it has in the catalogue or market.")
    offers: int = Field(description="How many price offers it has.")
    min_price: Decimal | None = Field(description="Its cheapest offer; null when none.")
    max_price: Decimal | None = Field(description="Its dearest offer; null when none.")
    city: str | None = Field(description="Its city, for a store's market supplier.")
    status: str | None = Field(description="Its account status, for a market supplier.")


class SuppliersOutput(BaseModel):
    suppliers: list[SupplierItem] = Field(description="Suppliers or vendors, by name.")
    more: bool = Field(description="Whether more match than were returned.")


class FoundProduct(BaseModel):
    """One product the account trades."""

    key: str = Field(description="The product's key in the catalogue.")
    name: str = Field(description="The product's name.")
    brand: str = Field(description="The brand.")
    category: str = Field(description="The category.")
    price: Decimal = Field(description="The price the account sees, in the account's currency.")
    stock: int | None = Field(description="Units in stock; null when unknown.")
    offers: int = Field(description="How many offers of the product the account has.")
    supplier: str | None = Field(description="The supplier, for a store's market row.")
    listing_id: UUID | None = Field(description="The listing id, for a store's market row.")


class FoundProducts(BaseModel):
    """The products found, with more of them behind the limit."""

    products: list[FoundProduct] = Field(description="The products, best match first.")
    more: bool = Field(description="Whether the account has more products matching.")






class SqlInput(Strict):
    """What to do with the catalogue's SQL editor."""

    action: Literal["set", "append", "clear", "run"] = Field(
        description="set or append text, clear it, or run it; run may carry a new query."
    )
    sql: str = Field(
        default="",
        max_length=4_000,
        description="The SQL text for set, append or run; set and append need it.",
    )


class SqlOutput(BaseModel):
    """The SQL action sent to the cabinet."""

    action: str = Field(description="The requested action.")
    sql: str = Field(description="The SQL text, empty for clear and for a run of the editor.")


class QueryProducts(Strict):
    """One read-only SQL statement over the catalogue's tables and view."""

    sql: str = Field(
        min_length=1,
        max_length=4_000,
        description=(
            "One SELECT or WITH over products, catalog_products, product_offers, vendors, "
            "price_lists, price_list_imports, markup_rules, markup_overrides, market_listings, "
            "catalog_views, catalog_exports, catalog_automation, catalog_runs or "
            "analytics_catalog_health. No comments, semicolons or writes."
        ),
    )


class ProductQueryOut(BaseModel):
    """The statement's columns, rows and why it could not run."""

    columns: list[str] = Field(description="Result column names, in order.")
    rows: list[dict[str, JsonValue]] = Field(description="Result rows as objects.")
    row_count: int = Field(description="How many rows this answer holds.")
    truncated: bool = Field(description="Whether more rows exist behind the limit.")
    duration_ms: int = Field(description="How long the database took.")
    error: str | None = Field(description="A refusal or query error, or null on success.")


SEARCH_PRODUCTS: Final = ToolSpec(
    name="catalog.search_products",
    toolset=TOOLSET,
    description=(
        "Find products in the account's catalogue: its own products when the account sells, "
        "or the suppliers' offers when it buys. Returns names, categories, prices, stock and "
        "suppliers. Use it for questions about products, prices and availability."
    ),
    input=SearchProducts,
    output=FoundProducts,
    effect=ToolEffect.READ,
    result_budget=BUDGET,
    timeout=timedelta(seconds=5),
)

QUERY: Final = ToolSpec(
    name="catalog.query",
    toolset=TOOLSET,
    description=(
        "Run one read-only SQL statement over the products page's own tables and view: "
        "catalog_products, product_offers, vendors, price_lists, markup rules, market "
        "listings, automation and analytics_catalog_health. Use it to read, filter and analyse "
        "prices, suppliers, catalog, markup, overlaps and automation; it never writes."
    ),
    input=QueryProducts,
    output=ProductQueryOut,
    effect=ToolEffect.READ,
    result_budget=BUDGET,
    timeout=timedelta(seconds=10),
)

SUPPLIERS: Final = ToolSpec(
    name="catalog.suppliers",
    toolset=TOOLSET,
    description=(
        "Read the suppliers behind the products: a supplier's own upstream vendors with their "
        "price lists, or a store's market supplier directory with cities, statuses, price "
        "ranges and product counts."
    ),
    input=SuppliersArgs,
    output=SuppliersOutput,
    effect=ToolEffect.READ,
    result_budget=BUDGET,
    timeout=timedelta(seconds=5),
)

SQL_EDITOR: Final = ToolSpec(
    name=SQL,
    toolset=TOOLSET,
    description=(
        "Change the SQL editor on the products page: set or append its text, clear it, or run "
        "a query in it. Use catalog.query when you need the rows analysed yourself."
    ),
    input=SqlInput,
    output=SqlOutput,
    effect=ToolEffect.CLIENT,
    result_budget=300,
    step_detail="action",
)
CATALOG_TOOLS: Final = (SEARCH_PRODUCTS, PRODUCT, MATCH, QUERY, SUPPLIERS, SQL_EDITOR)


def _matches_name(name: str, query: str | None) -> bool:
    """Whether a supplier's name contains the words the model asked for."""
    return query is None or query.casefold() in name.casefold()


async def _kind(
    transactions: HomeTransactions, ports: PortDirectory, home: Home, org: UUID
) -> AccountKind | None:
    """The account's side of the market, or None when it is not an account."""
    async with transactions.begin(TenancyScope(home, org_id=org), read_only=True) as session:
        facts = await ports.get(ACCOUNT_READER).account(session, org)
    return None if facts is None else facts.kind


def catalog_tools(  # noqa: C901 — five bound reads
    transactions: HomeTransactions, ports: PortDirectory
) -> tuple[AgentTool, ...]:
    """The bound catalogue read of Leo's `catalog` toolset."""
    reads, market = CatalogReads(transactions), MarketReads(transactions)

    async def search(arguments: SearchProducts, context: ToolContext) -> ToolResult[FoundProducts]:
        org = context.scope.org_id
        if org is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        kind = await _kind(transactions, ports, context.scope.home, org)
        if kind is AccountKind.SUPPLIER:
            own = await reads.products(
                context.scope.home,
                org,
                CatalogFilters(query=arguments.query),
                PageRequest(arguments.limit),
            )
            mine = [
                FoundProduct(
                    key=item.key,
                    name=item.name,
                    brand=item.brand,
                    category=item.category,
                    price=item.sale,
                    stock=item.stock,
                    offers=item.offers_count,
                    supplier=None,
                    listing_id=None,
                )
                for item in own.items
            ]
            return ToolResult(FoundProducts(products=mine, more=own.next_cursor is not None))
        if kind is AccountKind.STORE:
            offers = await market.rows(
                context.scope.home,
                MarketFilters(query=arguments.query),
                PageRequest(arguments.limit),
            )
            bought = [
                FoundProduct(
                    key=item.key,
                    name=item.name,
                    brand=item.brand,
                    category=item.category,
                    price=item.price,
                    stock=item.stock,
                    offers=item.offers_count,
                    supplier=item.supplier.name,
                    listing_id=item.listing_id,
                )
                for item in offers.items
            ]
            return ToolResult(FoundProducts(products=bought, more=offers.next_cursor is not None))
        return ToolResult.failed(ToolErrorCode.NOT_FOUND)


    async def query(arguments: QueryProducts, context: ToolContext) -> ToolResult[ProductQueryOut]:
        org = context.scope.org_id
        if org is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        answer = await SqlRunner(transactions).run(
            context.scope.home, org, arguments.sql
        )
        rows = [
            {
                column: cast(JsonValue, value)
                for column, value in zip(answer.columns, row, strict=True)
            }
            for row in answer.rows
        ]
        return ToolResult(
            ProductQueryOut(
                columns=answer.columns,
                rows=rows,
                row_count=len(rows),
                truncated=answer.truncated,
                duration_ms=answer.duration_ms,
                error=answer.error,
            )
        )


    async def suppliers(
        arguments: SuppliersArgs, context: ToolContext
    ) -> ToolResult[SuppliersOutput]:
        org = context.scope.org_id
        if org is None:
            return ToolResult.failed(ToolErrorCode.FORBIDDEN)
        kind = await _kind(transactions, ports, context.scope.home, org)
        if kind is AccountKind.SUPPLIER:
            vendors = await Vendors(transactions).list(context.scope.home, org)
            matched = [item for item in vendors if _matches_name(item.name, arguments.query)]
            return ToolResult(
                SuppliersOutput(
                    suppliers=[
                        SupplierItem(
                            id=item.id,
                            name=item.name,
                            products=item.offers,
                            offers=item.offers,
                            min_price=None,
                            max_price=None,
                            city=None,
                            status=None,
                        )
                        for item in matched[: arguments.limit]
                    ],
                    more=len(matched) > arguments.limit,
                )
            )
        if kind is AccountKind.STORE:
            market_suppliers = await market.suppliers(context.scope.home)
            market_matched = [
                item for item in market_suppliers if _matches_name(item.name, arguments.query)
            ]
            return ToolResult(
                SuppliersOutput(
                    suppliers=[
                        SupplierItem(
                            id=item.id,
                            name=item.name,
                            products=item.products,
                            offers=item.offers,
                            min_price=item.min_price,
                            max_price=item.max_price,
                            city=item.city,
                            status=item.status,
                        )
                        for item in market_matched[: arguments.limit]
                    ],
                    more=len(market_matched) > arguments.limit,
                )
            )
        return ToolResult.failed(ToolErrorCode.NOT_FOUND)


    async def sql_editor(
        arguments: SqlInput, context: ToolContext
    ) -> ToolResult[SqlOutput]:
        del context
        if arguments.action in {"set", "append"} and not arguments.sql.strip():
            return ToolResult.failed(ToolErrorCode.INVALID_ARGUMENTS, fields="sql")
        return ToolResult(SqlOutput(action=arguments.action, sql=arguments.sql))

    return (
        ReadTool(SEARCH_PRODUCTS, search),
        product_tool(transactions, ports),
        match_tool(transactions, ports),
        ReadTool(QUERY, query),
        ReadTool(SUPPLIERS, suppliers),
        ReadTool(SQL_EDITOR, sql_editor),
    )
