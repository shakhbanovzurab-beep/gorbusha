"""The operator dashboard's nested response models (G6.4, ADR 0091)."""

from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel

from gorbusha.features.analytics.channels.http.store import StoreCategoryOut
from gorbusha.features.analytics.domain.windows import EcosystemPeriod


class EcosystemStoresOut(BaseModel):
    """The store base and how many joined in the period."""

    total: int
    active: int
    paused: int
    pending: int
    new_in_period: int


class EcosystemSuppliersOut(BaseModel):
    """The supplier base and how many are verified."""

    total: int
    verified: int


class EcosystemStatusOut(BaseModel):
    """One status of the single order funnel."""

    key: str
    count: int
    amount: Decimal


class EcosystemRecentOut(BaseModel):
    """One of the newest orders, with both sides' names."""

    id: str
    number: str
    store: str
    supplier: str
    amount: Decimal
    status: str
    created_at: str


class EcosystemOrdersOut(BaseModel):
    """The one order funnel: both panels used to count the same orders twice."""

    count: int
    units: int
    amount: Decimal
    statuses: list[EcosystemStatusOut]
    recent: list[EcosystemRecentOut]


class EcosystemCatalogOut(BaseModel):
    """The live catalogue of both homes."""

    products: int
    in_stock: int
    out_of_stock: int
    no_stock: int
    suppliers: int
    average_price: Decimal
    categories: list[StoreCategoryOut]


class EcosystemTopStoreOut(BaseModel):
    """A store by purchases in the period."""

    id: str
    name: str
    city: str
    plan: str | None
    status: str
    orders: int
    revenue: Decimal


class EcosystemTopSupplierOut(BaseModel):
    """A supplier by orders received in the period."""

    id: str
    name: str
    city: str
    rating: float
    products: int
    orders: int
    amount: Decimal


class EcosystemAttentionOut(BaseModel):
    """What the operator should look at now."""

    new_incoming: int
    drafts: int
    in_transit: int
    out_of_stock: int
    paused_stores: int


class EcosystemFinanceOut(BaseModel):
    """Money, orders, sales, cancellations and people for the period."""

    gmv: Decimal
    orders: int
    units: int
    average_order: Decimal
    revenue: Decimal
    profit: Decimal
    margin: Decimal
    margin_percent: float | None
    sales: int
    average_sale: Decimal
    refunds: int
    refund_amount: Decimal
    cancelled: int
    cancelled_amount: Decimal
    cancelled_share: float | None
    active_stores: int
    active_suppliers: int
    users_total: int
    users_new: int
    users_active: int


class EcosystemPreviousOut(BaseModel):
    """The equal window before the dashboard's period."""

    gmv: Decimal
    orders: int
    revenue: Decimal
    sales: int


class EcosystemLeoOut(BaseModel):
    """Leo's spend and use in the period."""

    requests: int
    failed: int
    active_users: int
    cost_usd: Decimal
    cost_rub: Decimal | None
    input_tokens: int
    output_tokens: int
    cached_tokens: int
    audio_tokens: int
    image_tokens: int


class EcosystemStorageOut(BaseModel):
    """File storage across people and the 50 GiB thresholds."""

    used_bytes: int
    files: int
    limit_bytes: int
    over_80: int
    over_90: int
    over_100: int


class EcosystemSupplierRowOut(BaseModel):
    """One supplier in the admin's table."""

    id: str
    name: str
    city: str
    status: str
    verified: bool
    rating: float
    orders: int
    units: int
    gmv: Decimal
    margin: Decimal
    margin_percent: float | None
    stores: int
    cancelled: int
    cancelled_amount: Decimal
    products: int
    in_stock: int
    last_order: datetime | None
    last_import: datetime | None


class EcosystemStoreRowOut(BaseModel):
    """One store in the admin's table."""

    id: str
    name: str
    city: str
    status: str
    orders: int
    purchases: Decimal
    units: int
    average_order: Decimal
    revenue: Decimal
    profit: Decimal
    margin: Decimal
    margin_percent: float | None
    sales: int
    average_sale: Decimal
    refunds: int
    refund_amount: Decimal
    active_products: int
    last_order: datetime | None
    last_sale: datetime | None


class EcosystemPointOut(BaseModel):
    """One business day of the dashboard's charts."""

    day: date
    orders: int
    gmv: Decimal
    revenue: Decimal
    sales: int
    leo_cost_usd: Decimal
    storage_used: int


class EcosystemDashboardOut(BaseModel):
    """The operator dashboard's contract."""

    period: EcosystemPeriod
    since: date | None
    stores: EcosystemStoresOut
    suppliers: EcosystemSuppliersOut
    orders: EcosystemOrdersOut
    catalog: EcosystemCatalogOut
    top_stores: list[EcosystemTopStoreOut]
    top_suppliers: list[EcosystemTopSupplierOut]
    attention: EcosystemAttentionOut
    recent: list[EcosystemRecentOut]
    finance: EcosystemFinanceOut
    previous: EcosystemPreviousOut
    leo: EcosystemLeoOut
    storage: EcosystemStorageOut
    supplier_rows: list[EcosystemSupplierRowOut]
    store_rows: list[EcosystemStoreRowOut]
    series: list[EcosystemPointOut]
