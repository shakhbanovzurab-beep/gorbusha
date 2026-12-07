"""The account and team shapes the settings screens read."""

from datetime import date
from uuid import UUID

from pydantic import BaseModel

from gorbusha.features.workspaces.application.team import TeamFacts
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


class MemberView(BaseModel):
    membership_id: UUID
    user_id: UUID
    full_name: str
    email: str | None
    job_title: str
    permissions: list[str]
    is_owner: bool
    is_you: bool


class PositionView(BaseModel):
    job_title: str
    permissions: list[str]


class TeamView(BaseModel):
    account: AccountView
    items: list[MemberView]
    positions: list[PositionView]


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
        store=StoreView(profile=account.store.profile) if account.store is not None else None,
        avatar_url=avatar_url,
    )


def team_view(facts: TeamFacts, avatar_url: str | None = None) -> TeamView:
    return TeamView(
        account=account_view(facts.account, avatar_url),
        items=[
            MemberView(
                membership_id=item.membership_id,
                user_id=item.user_id,
                full_name=item.full_name,
                email=item.email,
                job_title=item.job_title.value,
                permissions=sorted(permission.value for permission in item.permissions),
                is_owner=item.is_owner,
                is_you=item.is_you,
            )
            for item in facts.members
        ],
        positions=[
            PositionView(
                job_title=title.value,
                permissions=sorted(permission.value for permission in permissions),
            )
            for title, permissions in facts.positions
        ],
    )
