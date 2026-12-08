"""The account and team shapes the settings screens read."""

from datetime import date
from uuid import UUID

from pydantic import BaseModel

from gorbusha.features.workspaces.contracts import AccountFacts


class SupplierView(BaseModel):
    specialization: str
    description: str
    rating: float
    delivery_days: int
    min_order: int
    tags: list[str]
    directory_status: str


class StoreView(BaseModel):
    profile: str
    telegram_username: str


class AccountView(BaseModel):
    account_id: UUID
    kind: str
    status: str
    name: str
    legal_name: str
    city: str
    address: str
    contact_name: str
    phone: str
    email: str
    since: date | None
    plan_id: UUID | None
    supplier: SupplierView | None
    store: StoreView | None
    avatar_url: str | None = None


def account_view(account: AccountFacts, avatar_url: str | None = None) -> AccountView:
    return AccountView(
        account_id=account.org_id,
        kind=account.kind.value,
        status=account.status.value,
        name=account.name,
        legal_name=account.legal_name,
        city=account.city,
        address=account.address,
        contact_name=account.contact_name,
        phone=account.phone,
        email=account.email,
        since=account.since,
        plan_id=account.plan_id,
        supplier=(
            SupplierView(
                specialization=account.supplier.specialization,
                description=account.supplier.description,
                rating=float(account.supplier.rating),
                delivery_days=account.supplier.delivery_days,
                min_order=account.supplier.min_order,
                tags=list(account.supplier.tags),
                directory_status=account.supplier.directory_status.value,
            )
            if account.supplier is not None
            else None
        ),
        store=(
            StoreView(
                profile=account.store.profile,
                telegram_username=account.store.telegram_username,
            )
            if account.store is not None
            else None
        ),
        avatar_url=avatar_url,
    )
