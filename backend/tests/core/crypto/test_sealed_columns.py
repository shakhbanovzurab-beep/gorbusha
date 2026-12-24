"""What a model may declare as sealed: one owner for a row and one key to walk by."""

import pytest
from sqlalchemy import Column, LargeBinary, MetaData, Table, Uuid

from gorbusha.core.crypto.sealed_columns import (
    SEALED_INFO_KEY,
    RowOwner,
    SealedTableError,
    sealed_tables,
)


def sealed(name: str, owner: RowOwner) -> Column[bytes]:
    return Column(name, LargeBinary, info={SEALED_INFO_KEY: owner})


def table(*columns: Column[bytes], keys: int = 1) -> Table:
    ids = [Column(f"id_{number}", Uuid, primary_key=True) for number in range(keys)]
    return Table("probe", MetaData(), *ids, Column("org_id", Uuid), *columns)


def test_a_table_without_sealed_columns_is_left_out() -> None:
    assert sealed_tables([table(Column("sha256", LargeBinary))]) == ()


def test_the_sealed_columns_and_their_owner_are_found() -> None:
    owner = RowOwner(org="org_id")

    [found] = sealed_tables([table(sealed("one", owner), sealed("two", owner))])

    assert [column.name for column in found.columns] == ["one", "two"]
    assert [column.name for column in found.owner_columns] == ["org_id"]


@pytest.mark.parametrize(
    "broken",
    [
        table(sealed("one", RowOwner(org="org_id")), sealed("two", RowOwner())),
        table(sealed("one", RowOwner(org="org_id")), keys=2),
        table(sealed("one", RowOwner(user="user_id"))),
    ],
    ids=["two owners", "two keys", "unknown owner column"],
)
def test_a_declaration_the_pass_cannot_walk_is_refused(broken: Table) -> None:
    with pytest.raises(SealedTableError):
        sealed_tables([broken])
