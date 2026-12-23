"""The words of an account every slice shares: its side of the market, state, jobs and rights."""

from enum import StrEnum


class AccountKind(StrEnum):
    """Which side of the marketplace an account is on."""

    SUPPLIER = "supplier"
    STORE = "store"


class AccountStatus(StrEnum):
    """Where an account is in its life; only `active` may trade."""

    PENDING = "pending"
    ACTIVE = "active"
    PAUSED = "paused"
    FROZEN = "frozen"


class JobTitle(StrEnum):
    """The job a person does in an account; it also sets what they may do.

    A supplier or a store is run by its head and worked by salespeople; there are no other
    roles in such a team (owner's decision, 2026-11-25).
    """

    HEAD = "head"
    SALES = "sales"


class Permission(StrEnum):
    """What a membership may do in its account."""

    CABINET = "cabinet"
    PRICES = "prices"
    ORDERS = "orders"
    BILLING = "billing"
    TEAM = "team"
