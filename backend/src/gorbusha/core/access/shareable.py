"""Shareable resources: the tables whose rows one access policy guards (§7, ADR 0053).

A slice declares each table whose rows an account's people work on together — meetings,
notes, folders, files, tasks — on its `FeatureModule.shareable`, naming the columns that place
a row: its id, its personal owner, its account and its access level. The policy
(`workspaces`) builds its predicate from the owner and the account, and the isolation gate
refuses a declared resource whose read paths have no isolation test (§14 rule 12). The
declaration lives in core because core's `FeatureModule` lists it and core cannot import a slice.
"""

import re
from dataclasses import dataclass
from typing import Final

from sqlalchemy import Table

RESOURCE_KIND: Final = re.compile(r"[a-z][a-z0-9_]{0,31}")


class ShareableResourceError(ValueError):
    """A declaration names a kind or a column the rules or the table do not allow."""


@dataclass(frozen=True, slots=True)
class ShareableResource:
    """One table whose rows are read through the access policy, and its columns.

    Personal rows have `org` and `access` empty; a workspace's rows have both (§7). The
    kind is the stable name grants, audit events and Leo's sources use for the resource.
    """

    kind: str
    table: Table
    id: str = "id"
    owner: str = "user_id"
    org: str = "org_id"
    access: str = "access"

    def __post_init__(self) -> None:
        if not RESOURCE_KIND.fullmatch(self.kind):
            message = f"ресурс {self.kind!r}: вид — snake_case до 32 символов"
            raise ShareableResourceError(message)
        missing = [name for name in self.column_names() if name not in self.table.c]
        if missing:
            message = f"ресурс {self.kind}: в таблице {self.table.name} нет колонок {missing}"
            raise ShareableResourceError(message)

    def column_names(self) -> tuple[str, str, str, str]:
        """The names of the id, owner, workspace and access columns, in that order."""
        return (self.id, self.owner, self.org, self.access)
