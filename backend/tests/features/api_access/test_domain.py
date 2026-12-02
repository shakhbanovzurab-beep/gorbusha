"""Key formats, scope matrix and the four rate plans (G5.1)."""

from datetime import UTC, datetime, timedelta

import pytest

from gorbusha.features.api_access.domain.keys import (
    ApiEnvironment,
    ApiKeyStatus,
    ApiScope,
    RateLimitInvalidError,
    ScopeNotAllowedError,
    allowed_scopes,
    check_rate_limit,
    check_scopes,
    digest_of,
    issue_secret,
    prefix_of,
    status_of,
)


def test_a_secret_names_its_environment_and_account_kind() -> None:
    issued = issue_secret(ApiEnvironment.LIVE, "supplier")

    assert issued.secret.startswith("sk_live_sup_")
    assert issued.prefix == prefix_of(issued.secret)
    assert issued.digest == digest_of(issued.secret)
    assert len(issued.digest) == 64


def test_the_scope_matrix_follows_the_account_kind() -> None:
    assert ApiScope.SALES_WRITE in allowed_scopes("store")
    assert ApiScope.SALES_WRITE not in allowed_scopes("supplier")
    assert ApiScope.PRICES_WRITE in allowed_scopes("supplier")
    assert ApiScope.STORES_READ in allowed_scopes("supplier")
    assert ApiScope.SUPPLIERS_READ in allowed_scopes("store")
    assert not allowed_scopes("store") & {ApiScope.PRICES_READ, ApiScope.PRICES_WRITE}


@pytest.mark.parametrize(
    ("kind", "scopes"),
    [
        ("store", []),
        ("store", [ApiScope.PRICES_WRITE]),
        ("supplier", [ApiScope.SALES_WRITE]),
        ("supplier", [ApiScope.SUPPLIERS_READ]),
    ],
)
def test_a_scope_outside_the_kind_is_refused(kind: str, scopes: list[ApiScope]) -> None:
    with pytest.raises(ScopeNotAllowedError):
        check_scopes(kind, scopes)


def test_the_rate_plan_is_one_of_four() -> None:
    assert [check_rate_limit(value) for value in (60, 300, 600, 3000)] == [
        60,
        300,
        600,
        3000,
    ]
    with pytest.raises(RateLimitInvalidError):
        check_rate_limit(120)


def test_an_expired_key_is_reported_as_expired_not_active() -> None:
    now = datetime(2026, 11, 23, tzinfo=UTC)

    assert status_of("active", now + timedelta(days=1), now) is ApiKeyStatus.ACTIVE
    assert status_of("active", now - timedelta(seconds=1), now) is ApiKeyStatus.EXPIRED
    assert status_of("revoked", None, now) is ApiKeyStatus.REVOKED
