"""Tenancy scope of one unit of work: whose data it touches (§7)."""

from dataclasses import dataclass
from uuid import UUID


@dataclass(frozen=True, slots=True)
class TenancyScope:
    """The account and company a transaction acts for.

    A request builds it from the access token; a task builds it from its payload. Without
    `user_id` and `org_id` the scope is the platform's own work, and row-level security shows
    it no company's rows.
    """

    user_id: UUID | None = None
    org_id: UUID | None = None
