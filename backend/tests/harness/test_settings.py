"""Harness settings come only from TEST_* and never reveal passwords."""

import pytest

from tests.harness.sample_environ import SAMPLE_PASSWORD, sample_environ, sample_url
from tests.harness.settings import DatabaseTarget, HarnessConfigurationError, HarnessSettings

ALL_DATABASE_VARIABLES = ["TEST_DATABASE_URL", "TEST_MIGRATION_DATABASE_URL"]


def test_reads_both_roles_of_the_database_and_the_slot_count() -> None:
    settings = HarnessSettings.from_environ(sample_environ())

    assert settings.database.application == DatabaseTarget(
        variable="TEST_DATABASE_URL",
        host="127.0.0.1",
        port=16433,
        user="gorbusha_app",
        password=SAMPLE_PASSWORD,
        database="gorbusha_test",
    )
    assert settings.database.migration.port == 15433
    assert settings.database.migration.user == "gorbusha_migrator"
    assert settings.database_slots == 8
    assert sorted(settings.database_variables()) == sorted(ALL_DATABASE_VARIABLES)


def test_never_falls_back_to_runtime_variables() -> None:
    runtime_only = {
        "DATABASE_URL": sample_url("gorbusha_app", 16433, database="gorbusha"),
        "MIGRATION_DATABASE_URL": sample_url("gorbusha_migrator", 15433, database="gorbusha"),
    }

    with pytest.raises(HarnessConfigurationError) as raised:
        HarnessSettings.from_environ(runtime_only)

    message = str(raised.value)
    for variable in [*ALL_DATABASE_VARIABLES, "TEST_DATABASE_SLOTS"]:
        assert f"{variable}: не задана" in message
    assert ".env.example" in message


@pytest.mark.parametrize(
    ("url", "reason"),
    [
        ("postgresql+asyncpg://u:p@127.0.0.1:5432/gorbusha_test", "схема адреса"),
        ("postgresql://u:p@127.0.0.1:5432/gorbusha_test?sslmode=require", "параметры"),
        ("postgresql://u@127.0.0.1:5432/gorbusha_test", "пароль"),
        ("postgresql://u:p@127.0.0.1:port/gorbusha_test", "порт"),
    ],
)
def test_rejects_a_malformed_url_naming_the_variable(url: str, reason: str) -> None:
    environ = sample_environ(TEST_MIGRATION_DATABASE_URL=url)

    with pytest.raises(HarnessConfigurationError, match=reason) as raised:
        HarnessSettings.from_environ(environ)

    assert "TEST_MIGRATION_DATABASE_URL" in str(raised.value)


@pytest.mark.parametrize("raw", ["0", "16", "-1", "eight", "8.0"])
def test_rejects_a_slot_count_outside_valkey_databases(raw: str) -> None:
    with pytest.raises(HarnessConfigurationError, match="от 1 до 15"):
        HarnessSettings.from_environ(sample_environ(TEST_DATABASE_SLOTS=raw))


def test_password_stays_out_of_errors_and_repr() -> None:
    broken = f"mysql://gorbusha_app:{SAMPLE_PASSWORD}@127.0.0.1:3306/gorbusha_test"
    with pytest.raises(HarnessConfigurationError) as raised:
        HarnessSettings.from_environ(sample_environ(TEST_DATABASE_URL=broken))

    target = HarnessSettings.from_environ(sample_environ()).database.application
    assert SAMPLE_PASSWORD not in str(raised.value)
    assert SAMPLE_PASSWORD not in repr(target)


def test_decodes_credentials_and_reads_ipv6_hosts() -> None:
    url = "postgresql://who%40ever:p%2Fss@[::1]:16433/gorbusha_test"

    target = HarnessSettings.from_environ(
        sample_environ(TEST_DATABASE_URL=url)
    ).database.application

    assert (target.host, target.user, target.password) == ("::1", "who@ever", "p/ss")


def test_slot_target_appends_the_slot_number() -> None:
    target = HarnessSettings.from_environ(sample_environ()).database.migration

    slot_target = target.for_slot(3)

    assert slot_target.database == "gorbusha_test_3"
    assert (slot_target.host, slot_target.port, slot_target.user) == (
        target.host,
        target.port,
        target.user,
    )
