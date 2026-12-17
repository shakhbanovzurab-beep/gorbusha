"""The declarative base of every table (ADR 0094: one database).

Constraint names follow one convention, so a migration can name the constraint it drops.
"""

from typing import Final

from sqlalchemy import Index, MetaData, Table
from sqlalchemy.orm import DeclarativeBase

NAMING_CONVENTION: Final = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}
SEEDED_INFO_KEY: Final = "seeded_by_migration"


class ModelBase(DeclarativeBase):
    """Base class of the ORM models of every slice."""

    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def trigram_index(name: str, column: str) -> Index:
    """A GIN trigram index for a text column searched with ILIKE."""
    return Index(name, column, postgresql_using="gin", postgresql_ops={column: "gin_trgm_ops"})


def table_info(*, seeded_by_migration: bool = False) -> dict[str, object]:
    """`info` of a table for `__table_args__`: whether a migration writes its rows.

    Tests clear every table between themselves except those a migration fills.
    """
    return {SEEDED_INFO_KEY: seeded_by_migration}


def is_seeded_by_migration(table: Table) -> bool:
    """The table's rows come from a migration, not from the application."""
    return bool(table.info.get(SEEDED_INFO_KEY, False))
