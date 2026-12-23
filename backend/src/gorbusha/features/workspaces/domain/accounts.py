"""Accounts and the people in them (G0.2; ADR 0076).

A supplier or a store is an account with a team. A membership carries a job title; the
title decides the permissions of the person in that account. Ownership is a separate
flag: the head is normally the owner, but ownership can be transferred without changing
the job title. The workspace role of the retained Gorbusha slices is derived here until
G0.3 replaces the access policy.
"""

from collections.abc import Iterable, Mapping
from enum import StrEnum
from typing import Final

from gorbusha.core.access.accounts import AccountStatus, JobTitle, Permission
from gorbusha.features.workspaces.domain.roles import WorkspaceRole


class DirectoryStatus(StrEnum):
    """How the operator sees a supplier in the public directory."""

    VERIFIED = "verified"
    NEW = "new"


JOB_TITLES: Final = tuple(JobTitle)

JOB_TITLE_LABELS: Final[Mapping[JobTitle, str]] = {
    JobTitle.HEAD: "Head",
    JobTitle.SALES: "Sales",
}

# The cabinet's access table (frontend `features/settings/domain/team.ts`).
POSITION_ACCESS: Final[Mapping[JobTitle, frozenset[Permission]]] = {
    JobTitle.HEAD: frozenset(Permission),
    JobTitle.SALES: frozenset({Permission.CABINET, Permission.PRICES, Permission.ORDERS}),
}

# The head keeps billing and team to themselves; ownership adds nothing beyond the head.
OWNER_ONLY: Final = frozenset({Permission.BILLING, Permission.TEAM})


def permissions_of(
    job_title: JobTitle,
    *,
    is_owner: bool,
    overrides: Iterable[str] | None = None,
) -> frozenset[Permission]:
    """The permissions a membership carries.

    An explicit set (the head edited them for this person) wins; without one the job title
    decides, and a non-head never gets billing or team by default.
    """
    if is_owner:
        return frozenset(Permission)
    if overrides is not None:
        return frozenset(Permission(value) for value in overrides)
    if job_title is JobTitle.HEAD:
        return POSITION_ACCESS[JobTitle.HEAD]
    return POSITION_ACCESS[job_title] - OWNER_ONLY


def role_of(job_title: JobTitle, *, is_owner: bool) -> WorkspaceRole:
    """The retained slices' role for a membership, derived until G0.3.

    A head is the owner (or an admin when ownership moved); everyone else is a member.
    The guest role has no job title and is not reachable from the account API.
    """
    if is_owner:
        return WorkspaceRole.OWNER
    if job_title is JobTitle.HEAD:
        return WorkspaceRole.ADMIN
    return WorkspaceRole.MEMBER


def job_title_of(role: WorkspaceRole) -> JobTitle:
    """The job title of a legacy workspace membership, for backfill and migration."""
    match role:
        case WorkspaceRole.OWNER | WorkspaceRole.ADMIN:
            return JobTitle.HEAD
        case WorkspaceRole.MEMBER | WorkspaceRole.GUEST:
            return JobTitle.SALES


def may_trade(status: AccountStatus) -> bool:
    """Only an active account may place or receive orders and issue keys."""
    return status is AccountStatus.ACTIVE
