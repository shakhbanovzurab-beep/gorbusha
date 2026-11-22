"""The account model's pure rules: kinds, job titles and permissions (G0.2)."""

from gorbusha.features.workspaces.domain.accounts import (
    AccountKind,
    AccountStatus,
    JobTitle,
    Permission,
    job_title_of,
    may_trade,
    permissions_of,
    role_of,
)
from gorbusha.features.workspaces.domain.roles import WorkspaceRole

ALL = frozenset(Permission)


def test_the_head_keeps_every_permission() -> None:
    assert permissions_of(JobTitle.HEAD, is_owner=True) == ALL
    assert permissions_of(JobTitle.HEAD, is_owner=False) == ALL


def test_the_other_titles_follow_the_cabinet_matrix() -> None:
    assert permissions_of(JobTitle.BUYER, is_owner=False) == frozenset(
        {Permission.CABINET, Permission.PRICES, Permission.ORDERS}
    )
    assert permissions_of(JobTitle.ANALYST, is_owner=False) == frozenset(
        {Permission.CABINET, Permission.PRICES}
    )
    assert permissions_of(JobTitle.ASSISTANT, is_owner=False) == frozenset(
        {Permission.CABINET, Permission.ORDERS}
    )


def test_ownership_never_widens_a_non_head() -> None:
    assert permissions_of(JobTitle.BUYER, is_owner=True) == permissions_of(
        JobTitle.BUYER, is_owner=False
    )


def test_the_legacy_role_is_derived_from_the_title_and_the_owner_flag() -> None:
    assert role_of(JobTitle.HEAD, is_owner=True) is WorkspaceRole.OWNER
    assert role_of(JobTitle.HEAD, is_owner=False) is WorkspaceRole.ADMIN
    assert role_of(JobTitle.BUYER, is_owner=False) is WorkspaceRole.MEMBER
    assert job_title_of(WorkspaceRole.OWNER) is JobTitle.HEAD
    assert job_title_of(WorkspaceRole.ADMIN) is JobTitle.HEAD
    assert job_title_of(WorkspaceRole.MEMBER) is JobTitle.BUYER
    assert job_title_of(WorkspaceRole.GUEST) is JobTitle.ASSISTANT


def test_only_an_active_account_trades() -> None:
    assert may_trade(AccountStatus.ACTIVE)
    assert not may_trade(AccountStatus.PENDING)
    assert not may_trade(AccountStatus.PAUSED)
    assert not may_trade(AccountStatus.FROZEN)


def test_the_account_kinds_are_the_two_sides_of_the_market() -> None:
    assert {kind.value for kind in AccountKind} == {"supplier", "store"}
