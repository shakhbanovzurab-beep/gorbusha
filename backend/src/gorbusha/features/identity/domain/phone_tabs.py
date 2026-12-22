"""The phone's bottom bar: which sections of a cabinet it holds, and in which order.

A phone keeps up to five sections at the bottom of the screen; the menu in the header opens
the rest. The supplier's and the store's cabinets and the admin panel have different
sections, so each keeps its own choice. A section is named by the last segment of its page's
address. The choice may name a work tool that is switched off: the cabinet leaves it out
until the tool is on again.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace
from enum import StrEnum
from typing import Final, TypedDict

PHONE_TABS_MIN: Final = 1
PHONE_TABS_MAX: Final = 5


class SupplierSection(StrEnum):
    """The sections of the supplier's cabinet."""

    DASHBOARD = "dashboard"
    PRODUCTS = "products"
    STORES = "stores"
    ORDERS = "orders"
    MESSAGES = "messages"
    MEETINGS = "meetings"
    MAIL = "mail"
    CALENDAR = "calendar"
    KANBAN = "kanban"
    WHITEBOARDS = "whiteboards"
    FILE_MANAGER = "file-manager"


class StoreSection(StrEnum):
    """The sections of the store's cabinet."""

    DASHBOARD = "dashboard"
    PRODUCTS = "products"
    ORDERS = "orders"
    MY_PRODUCTS = "my-products"
    SALES = "sales"
    SUPPLIERS = "suppliers"
    MESSAGES = "messages"
    MEETINGS = "meetings"
    MAIL = "mail"
    CALENDAR = "calendar"
    KANBAN = "kanban"
    WHITEBOARDS = "whiteboards"
    FILE_MANAGER = "file-manager"


class AdminSection(StrEnum):
    """The sections of the admin panel."""

    DASHBOARD = "dashboard"
    USERS = "users"
    PLANS = "plans"
    AI_MODELS = "ai-models"
    LIVEKIT = "livekit"
    SUPPORT = "support"
    COMPLAINTS = "complaints"


SUPPLIER_TABS: Final = (
    SupplierSection.DASHBOARD,
    SupplierSection.PRODUCTS,
    SupplierSection.STORES,
    SupplierSection.ORDERS,
    SupplierSection.MESSAGES,
)
STORE_TABS: Final = (
    StoreSection.DASHBOARD,
    StoreSection.PRODUCTS,
    StoreSection.ORDERS,
    StoreSection.SALES,
    StoreSection.MESSAGES,
)
ADMIN_TABS: Final = (
    AdminSection.DASHBOARD,
    AdminSection.USERS,
    AdminSection.AI_MODELS,
    AdminSection.SUPPORT,
    AdminSection.COMPLAINTS,
)


@dataclass(frozen=True, slots=True)
class PhoneTabs:
    """The bottom bar of each panel, in the order the phone shows it."""

    supplier: tuple[SupplierSection, ...] = SUPPLIER_TABS
    store: tuple[StoreSection, ...] = STORE_TABS
    admin: tuple[AdminSection, ...] = ADMIN_TABS


class PhoneTabsChanges(TypedDict, total=False):
    """The panels whose bottom bar a change names; each is replaced as a whole."""

    supplier: tuple[SupplierSection, ...]
    store: tuple[StoreSection, ...]
    admin: tuple[AdminSection, ...]


def well_formed(sections: Sequence[StrEnum]) -> bool:
    """Whether a bar holds one to five sections, each once."""
    return PHONE_TABS_MIN <= len(sections) <= PHONE_TABS_MAX and len(set(sections)) == len(sections)


def changed_tabs(current: PhoneTabs, changes: PhoneTabsChanges) -> PhoneTabs:
    """The bars with the named panels replaced."""
    return replace(
        current,
        supplier=changes.get("supplier", current.supplier),
        store=changes.get("store", current.store),
        admin=changes.get("admin", current.admin),
    )
