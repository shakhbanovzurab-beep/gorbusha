"""Leo's `catalog` toolset: the account's products and the market (G8.7).

One read over the products the account trades: a supplier's own catalogue, or the market a
store buys from. The account is the thread's, never an id the model names, so a question
asked in one account never reads another's rows.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from decimal import Decimal
from http import HTTPStatus
from typing import Final, Literal, Self, cast
from uuid import UUID

from pydantic import BaseModel, Field, JsonValue, model_validator

from gorbusha.core.agent_tools.bindings import AgentTool, ReadTool, WriteTool
from gorbusha.core.agent_tools.client import SQL
from gorbusha.core.agent_tools.context import ToolContext
from gorbusha.core.agent_tools.results import (
    PlannedEffect,
    Preview,
    ToolError,
    ToolErrorCode,
    ToolResult,
)
from gorbusha.core.agent_tools.spec import Reversibility, ToolEffect, ToolSpec
from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.idempotency.action_items import ActionItems
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.pagination.page import PageRequest
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.catalog.application.automation import Automation, AutomationPatch
from gorbusha.features.catalog.application.catalog_query import CatalogFilters
from gorbusha.features.catalog.application.catalog_reads import CatalogReads
from gorbusha.features.catalog.application.market_query import MarketFilters
from gorbusha.features.catalog.application.market_reads import MarketReads
from gorbusha.features.catalog.application.markup import (
    Markup,
    MarkupRuleDraft,
    MarkupRulePatch,
)
from gorbusha.features.catalog.application.schema import CatalogSchema
from gorbusha.features.catalog.application.sql_query import SqlRunner
from gorbusha.features.catalog.application.vendors import Vendors
from gorbusha.features.catalog.channels.agent_match import MATCH, match_tool
from gorbusha.features.catalog.channels.agent_product import PRODUCT, product_tool
from gorbusha.features.catalog.channels.agent_settings_previews import SETTINGS
from gorbusha.features.catalog.domain.sql_style import format_sql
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
    products: int = Field(
        description="How many distinct products it has in the catalogue or market."
    )
    offers: int = Field(description="How many price offers it has.")
    price_lists: int = Field(
        default=0,
        description="How many price lists were uploaded from it; 0 for a market supplier.",
    )
    last_uploaded_at: datetime | None = Field(
        default=None,
        description="When its latest price list was uploaded; null when there is none.",
    )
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


class SchemaArgs(Strict):
    """Which table to inspect, and how many rows of it to show."""

    table: str | None = Field(
        default=None,
        max_length=120,
        description=(
            "One table or view from the allowlist; omit to list every table and its columns."
        ),
    )
    sample_rows: int = Field(
        default=3, ge=0, le=5, description="Rows of that table to show as real examples."
    )


class TableSchema(BaseModel):
    """One table or view as Leo may query it."""

    name: str = Field(description="The table or view's SQL name.")
    columns: list[str] = Field(
        description='Columns as "name type", with "not null" where it applies.'
    )
    row_count: int | None = Field(
        default=None, description="Its row count when one table was asked for; else null."
    )
    sample: list[dict[str, JsonValue]] | None = Field(
        default=None, description="A few real rows when one table was asked for; else null."
    )


class SchemaOutput(BaseModel):
    """The catalogue's tables and columns, and a table's contents when asked."""

    tables: list[TableSchema] = Field(description="Tables and views in the SQL allowlist.")


class SqlInput(Strict):
    """What to do with the catalogue's SQL editor."""

    action: Literal["set", "append", "clear", "run"] = Field(
        description=(
            "set or append text, clear it, or run a query. run executes it here and returns "
            "the rows; set and append only fill the editor."
        )
    )
    sql: str = Field(
        default="",
        max_length=4_000,
        description=(
            "The SQL text for set, append or run; run needs it. Write ANSI/ISO SQL in the "
            "PostgreSQL dialect: upper-case keywords, one clause per line, explicit JOIN ... "
            "ON, table aliases and a LIMIT when exploring."
        ),
    )

    @model_validator(mode="after")
    def run_has_sql(self) -> Self:
        """A run executes a statement; the editor's old text is not visible to the server."""
        if self.action == "run" and not self.sql.strip():
            message = "run needs the sql to execute"
            raise ValueError(message)
        return self


class SqlOutput(BaseModel):
    """The SQL action sent to the cabinet, and the rows a run returned."""

    action: str = Field(description="The requested action.")
    sql: str = Field(description="The SQL text, empty for clear.")
    columns: list[str] = Field(default_factory=list, description="Result columns of a run.")
    rows: list[dict[str, JsonValue]] = Field(
        default_factory=list, description="Up to 50 result rows of a run, as objects."
    )
    row_count: int = Field(default=0, description="How many rows this answer holds.")
    truncated: bool = Field(default=False, description="Whether more rows exist behind the 50.")
    duration_ms: int | None = Field(default=None, description="How long the database took.")
    error: str | None = Field(
        default=None, description="Why a run was refused or failed; null on success."
    )


class MarkupChange(Strict):
    action: Literal["create", "update", "toggle", "delete"] = Field(
        description="What to do with the markup rule."
    )
    rule_id: UUID | None = Field(default=None, description="The rule, for update/toggle/delete.")
    scope: Literal["all", "category", "vendor", "product"] | None = Field(
        default=None, description="Where the rule applies."
    )
    target: str | None = Field(default=None, max_length=200, description="Its target.")
    kind: Literal["percent", "fixed"] | None = Field(
        default=None, description="A share of the purchase price or a fixed sum."
    )
    value: Decimal | None = Field(default=None, ge=0, description="The markup's value.")
    active: bool | None = Field(default=None, description="Whether it applies.")
    priority: int | None = Field(default=None, ge=0, description="Higher wins in one scope.")


class AutomationChange(Strict):
    schedule: Literal["off", "hourly", "daily", "weekly"] | None = Field(
        default=None, description="When the catalogue recalculates."
    )
    recalc: bool | None = Field(default=None, description="Recalculate prices automatically.")
    new_items: bool | None = Field(default=None, description="Include new items.")
    notify: bool | None = Field(default=None, description="Notify about changes.")
    threshold: int | None = Field(default=None, ge=0, le=100, description="Notification threshold.")
    notify_new_vendors: bool | None = Field(default=None, description="Notify about new suppliers.")


class ChangeSettings(Strict):
    markup: MarkupChange | None = Field(default=None, description="A markup rule change.")
    automation: AutomationChange | None = Field(default=None, description="Automation settings.")


class SettingsChanged(BaseModel):
    action: str = Field(description="What changed.")
    rule_id: UUID | None = Field(description="The rule touched, when there is one.")


class QueryProducts(Strict):
    """One allowed SQL statement over the catalogue's tables and view."""

    sql: str = Field(
        min_length=1,
        max_length=4_000,
        description=(
            "One SELECT, WITH, INSERT, UPDATE, DELETE or TRUNCATE over products, "
            "catalog_products, "
            "product_offers, vendors, price_lists, price_list_imports, markup_rules, "
            "markup_overrides, market_listings, catalog_views, catalog_exports, "
            "catalog_automation, catalog_runs or analytics_catalog_health. Call catalog.schema "
            "first for the columns and a sample of the rows. Write ANSI/ISO SQL in the "
            "PostgreSQL dialect: upper-case keywords, one clause per line, explicit JOIN ... ON, "
            "aliases and qualified columns. No comments, semicolons, table creation, schema "
            "changes or table/column renames; add LIMIT when exploring."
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
        "Run one SQL statement over the products page's own tables and view: "
        "catalog_products, product_offers, vendors, price_lists, markup rules, market "
        "listings, automation and analytics_catalog_health. Call catalog.schema first to see "
        "the tables, their columns and sample rows. It reads, filters, analyses and changes "
        "rows: INSERT, UPDATE, DELETE and TRUNCATE are allowed, while table creation, schema "
        "changes, drops and renames are refused. Write ANSI/ISO SQL in the PostgreSQL dialect with "
        "upper-case keywords and one clause per line."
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
        "Read the suppliers behind the products: a supplier's own upstream vendors with how "
        "many price lists were uploaded from each, when the latest was uploaded, and their "
        "product and offer counts; or a store's market supplier directory with cities, "
        "statuses, price ranges and product counts. Use it for questions about where the "
        "uploaded goods came from."
    ),
    input=SuppliersArgs,
    output=SuppliersOutput,
    effect=ToolEffect.READ,
    result_budget=BUDGET,
    timeout=timedelta(seconds=5),
)

SCHEMA: Final = ToolSpec(
    name="catalog.schema",
    toolset=TOOLSET,
    description=(
        "Read the catalogue's SQL schema before writing a query: every allowed table and view "
        "with its columns. With table='…' it also returns the row count and a few real rows, "
        "so you can see the data's shape and contents. The console's SQL and catalog.query use "
        "the same allowlist; use ANSI/ISO SQL in the PostgreSQL dialect."
    ),
    input=SchemaArgs,
    output=SchemaOutput,
    effect=ToolEffect.READ,
    result_budget=BUDGET,
    timeout=timedelta(seconds=5),
)
SQL_EDITOR: Final = ToolSpec(
    name=SQL,
    toolset=TOOLSET,
    description=(
        "Change the SQL editor on the products page, and see what a query returns: set or "
        "append formatted SQL, clear it, or run a statement here and in the editor. A run "
        "returns its columns and up to 50 rows to you; use catalog.query for larger analysis."
    ),
    input=SqlInput,
    output=SqlOutput,
    effect=ToolEffect.CLIENT,
    result_budget=BUDGET,
    step_detail="action",
)
SETTINGS_WRITE: Final = ToolSpec(
    name="catalog.settings",
    toolset=TOOLSET,
    description=(
        "Change the markup rules or the catalogue automation. Use catalog.query first to read "
        "markup_rules and catalog_automation; the person approves a card with the change."
    ),
    input=ChangeSettings,
    output=SettingsChanged,
    effect=ToolEffect.WRITE,
    reversibility=Reversibility.REVERSIBLE,
    invalidates=("catalog",),
    result_budget=600,
    timeout=timedelta(seconds=15),
    previews=(SETTINGS,),
)
CATALOG_TOOLS: Final = (
    SEARCH_PRODUCTS,
    PRODUCT,
    MATCH,
    QUERY,
    SUPPLIERS,
    SCHEMA,
    SQL_EDITOR,
    SETTINGS_WRITE,
)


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


@dataclass(frozen=True, slots=True)
class _Catalog:
    """The catalogue services one bound toolset shares."""

    transactions: HomeTransactions
    ports: PortDirectory
    markup: Markup
    automation: Automation
    items: ActionItems
    reads: CatalogReads
    market: MarketReads


async def _search_products(
    arguments: SearchProducts, context: ToolContext, catalog: _Catalog
) -> ToolResult[FoundProducts]:
    """The products of the account's own catalogue or of the market it buys from."""
    org = context.scope.org_id
    if org is None:
        return ToolResult.failed(ToolErrorCode.FORBIDDEN)
    kind = await _kind(catalog.transactions, catalog.ports, context.scope.home, org)
    if kind is AccountKind.SUPPLIER:
        own = await catalog.reads.products(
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
        offers = await catalog.market.rows(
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


async def _query_products(
    arguments: QueryProducts, context: ToolContext, catalog: _Catalog
) -> ToolResult[ProductQueryOut]:
    """One allowed statement over the catalogue's tables and view."""
    org = context.scope.org_id
    if org is None:
        return ToolResult.failed(ToolErrorCode.FORBIDDEN)
    answer = await SqlRunner(catalog.transactions).run(context.scope.home, org, arguments.sql)
    rows = [
        {column: cast(JsonValue, value) for column, value in zip(answer.columns, row, strict=True)}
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


async def _suppliers(
    arguments: SuppliersArgs, context: ToolContext, catalog: _Catalog
) -> ToolResult[SuppliersOutput]:
    """The vendors behind a supplier's catalogue, or a store's market suppliers."""
    org = context.scope.org_id
    if org is None:
        return ToolResult.failed(ToolErrorCode.FORBIDDEN)
    kind = await _kind(catalog.transactions, catalog.ports, context.scope.home, org)
    if kind is AccountKind.SUPPLIER:
        vendors = await Vendors(catalog.transactions).list(context.scope.home, org)
        matched = [item for item in vendors if _matches_name(item.name, arguments.query)]
        return ToolResult(
            SuppliersOutput(
                suppliers=[
                    SupplierItem(
                        id=item.id,
                        name=item.name,
                        products=item.products,
                        offers=item.offers,
                        price_lists=item.price_lists,
                        last_uploaded_at=item.last_uploaded_at,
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
        market_suppliers = await catalog.market.suppliers(context.scope.home)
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
                        price_lists=0,
                        last_uploaded_at=None,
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


async def _schema(
    arguments: SchemaArgs, context: ToolContext, catalog: _Catalog
) -> ToolResult[SchemaOutput]:
    """The catalogue's tables, with a table's row count and sample when asked."""
    org = context.scope.org_id
    if org is None:
        return ToolResult.failed(ToolErrorCode.FORBIDDEN)
    try:
        tables = await CatalogSchema(catalog.transactions).read(
            context.scope.home, org, arguments.table, arguments.sample_rows
        )
    except AppError as error:
        code = ToolErrorCode.NOT_FOUND if error.status == 404 else ToolErrorCode.FAILED
        return ToolResult.failed(code)
    return ToolResult(
        SchemaOutput(
            tables=[
                TableSchema(
                    name=table.name,
                    columns=[column.words() for column in table.columns],
                    row_count=table.row_count,
                    sample=(
                        None
                        if table.row_count is None
                        else [
                            {key: cast(JsonValue, value) for key, value in row.items()}
                            for row in (table.sample or ())
                        ]
                    ),
                )
                for table in tables
            ]
        )
    )


async def _sql_editor(
    arguments: SqlInput, context: ToolContext, catalog: _Catalog
) -> ToolResult[SqlOutput]:
    """The SQL editor action, running a statement with up to fifty rows."""
    if arguments.action in {"set", "append"} and not arguments.sql.strip():
        return ToolResult.failed(ToolErrorCode.INVALID_ARGUMENTS, fields="sql")
    if arguments.action != "run":
        return ToolResult(
            SqlOutput(
                action=arguments.action,
                sql=format_sql(arguments.sql) if arguments.sql else "",
            )
        )
    org = context.scope.org_id
    if org is None:
        return ToolResult.failed(ToolErrorCode.FORBIDDEN)
    statement = format_sql(arguments.sql)
    answer = await SqlRunner(catalog.transactions, max_rows=50).run(
        context.scope.home, org, statement
    )
    rows = [
        {column: cast(JsonValue, value) for column, value in zip(answer.columns, row, strict=True)}
        for row in answer.rows
    ]
    return ToolResult(
        SqlOutput(
            action="run",
            sql=statement,
            columns=answer.columns,
            rows=rows,
            row_count=len(rows),
            truncated=answer.truncated,
            duration_ms=answer.duration_ms,
            error=answer.error,
        )
    )


def _markup_plan(change: MarkupChange, org: UUID) -> PlannedEffect | ToolError:
    """A markup rule change frozen with its rule or its target."""
    if change.action in {"update", "toggle", "delete"} and change.rule_id is None:
        return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "rule_id"})
    if change.action == "create" and (
        change.scope is None or change.target is None or change.kind is None or change.value is None
    ):
        return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "scope"})
    data: dict[str, JsonValue] = {
        "kind": "markup",
        "markup": change.model_dump(mode="json"),
        "action": f"markup_{change.action}",
        "target": change.target,
    }
    return PlannedEffect((str(change.rule_id or "markup"),), data, org_id=org)


def _automation_plan(change: AutomationChange, org: UUID) -> PlannedEffect:
    """The automation settings frozen as one change."""
    data = {
        "kind": "automation",
        "automation": change.model_dump(mode="json"),
        "action": "automation",
        "target": None,
    }
    return PlannedEffect(("automation",), data, org_id=org)


async def _settings_plan(
    arguments: ChangeSettings, context: ToolContext
) -> PlannedEffect | ToolError:
    """The settings change frozen into a markup or automation effect."""
    org = context.scope.org_id
    if org is None:
        return ToolError(ToolErrorCode.FORBIDDEN)
    if arguments.markup is not None:
        return _markup_plan(arguments.markup, org)
    if arguments.automation is not None:
        return _automation_plan(arguments.automation, org)
    return ToolError(ToolErrorCode.INVALID_ARGUMENTS, {"fields": "markup"})


async def _settings_preview(planned: PlannedEffect, context: ToolContext) -> Preview:
    """The action and target shown on the approval card."""
    del context
    data = dict(planned.data)
    raw_target = data.get("target")
    return Preview(
        SETTINGS.key,
        {
            "action": str(data.get("action")),
            "target": raw_target if isinstance(raw_target, str) else None,
        },
    )


async def _settings_execute(
    planned: PlannedEffect, context: ToolContext, key: str, catalog: _Catalog
) -> ToolResult[SettingsChanged]:
    """The planned markup or automation change applied once for the item's key."""
    org = context.scope.org_id
    if org is None:
        return ToolResult.failed(ToolErrorCode.FORBIDDEN)
    data = dict(planned.data)
    action = str(data["action"])
    async with catalog.transactions.begin(context.scope) as session:

        async def effect() -> SettingsChanged:
            if action == "automation":
                raw = data.get("automation")
                automation_change = AutomationChange.model_validate(raw)
                await catalog.automation.update(
                    context.scope.home,
                    org,
                    AutomationPatch(
                        schedule=automation_change.schedule,
                        recalc=automation_change.recalc,
                        new_items=automation_change.new_items,
                        notify=automation_change.notify,
                        threshold=automation_change.threshold,
                        notify_new_vendors=automation_change.notify_new_vendors,
                    ),
                )
                return SettingsChanged(action="automation", rule_id=None)
            markup_change = MarkupChange.model_validate(data.get("markup"))
            if markup_change.action == "create":
                made = await catalog.markup.create_rule(
                    context.scope.home,
                    org,
                    MarkupRuleDraft(
                        scope=markup_change.scope or "all",
                        target=markup_change.target or "all",
                        kind=markup_change.kind or "percent",
                        value=markup_change.value or Decimal(0),
                        active=(True if markup_change.active is None else markup_change.active),
                        priority=markup_change.priority or 0,
                    ),
                )
                return SettingsChanged(action="markup_create", rule_id=made.id)
            if markup_change.rule_id is None:
                raise AppError("markup_rule_not_found", HTTPStatus.NOT_FOUND)
            if markup_change.action == "toggle":
                made = await catalog.markup.toggle_rule(
                    context.scope.home, org, markup_change.rule_id
                )
                return SettingsChanged(action="markup_toggle", rule_id=made.id)
            if markup_change.action == "delete":
                await catalog.markup.delete_rule(context.scope.home, org, markup_change.rule_id)
                return SettingsChanged(action="markup_delete", rule_id=markup_change.rule_id)
            changed = await catalog.markup.update_rule(
                context.scope.home,
                org,
                markup_change.rule_id,
                MarkupRulePatch(
                    scope=markup_change.scope,
                    target=markup_change.target,
                    kind=markup_change.kind,
                    value=markup_change.value,
                    active=markup_change.active,
                    priority=markup_change.priority,
                ),
            )
            return SettingsChanged(action="markup_update", rule_id=changed.id)

        outcome = await catalog.items.once(
            session, (key, f"catalog.{action}", 1), SettingsChanged, effect
        )
    return ToolResult(outcome)


def _catalog_sources(catalog: _Catalog) -> AgentTool:
    """The product search over the account's catalogue or its market."""

    async def search(arguments: SearchProducts, context: ToolContext) -> ToolResult[FoundProducts]:
        return await _search_products(arguments, context, catalog)

    return ReadTool(SEARCH_PRODUCTS, search)


def _catalog_reads(catalog: _Catalog) -> tuple[AgentTool, ...]:
    """The SQL reads: the query, the suppliers, the schema and the editor."""

    async def query(arguments: QueryProducts, context: ToolContext) -> ToolResult[ProductQueryOut]:
        return await _query_products(arguments, context, catalog)

    async def suppliers(
        arguments: SuppliersArgs, context: ToolContext
    ) -> ToolResult[SuppliersOutput]:
        return await _suppliers(arguments, context, catalog)

    async def schema(arguments: SchemaArgs, context: ToolContext) -> ToolResult[SchemaOutput]:
        return await _schema(arguments, context, catalog)

    async def sql_editor(arguments: SqlInput, context: ToolContext) -> ToolResult[SqlOutput]:
        return await _sql_editor(arguments, context, catalog)

    return (
        ReadTool(QUERY, query),
        ReadTool(SUPPLIERS, suppliers),
        ReadTool(SCHEMA, schema),
        ReadTool(SQL_EDITOR, sql_editor),
    )


def _catalog_writes(catalog: _Catalog) -> tuple[AgentTool, ...]:
    """The settings write: markup rules and catalogue automation."""

    async def execute(
        planned: PlannedEffect, context: ToolContext, key: str
    ) -> ToolResult[SettingsChanged]:
        return await _settings_execute(planned, context, key, catalog)

    return (WriteTool(SETTINGS_WRITE, _settings_plan, _settings_preview, execute),)


def catalog_tools(
    transactions: HomeTransactions,
    ports: PortDirectory,
    markup: Markup,
    automation: Automation,
    items: ActionItems,
) -> tuple[AgentTool, ...]:
    """The bound catalogue reads and settings write of Leo's `catalog` toolset."""
    catalog = _Catalog(
        transactions=transactions,
        ports=ports,
        markup=markup,
        automation=automation,
        items=items,
        reads=CatalogReads(transactions),
        market=MarketReads(transactions),
    )
    return (
        _catalog_sources(catalog),
        product_tool(transactions, ports),
        match_tool(transactions, ports),
        *_catalog_reads(catalog),
        *_catalog_writes(catalog),
    )
