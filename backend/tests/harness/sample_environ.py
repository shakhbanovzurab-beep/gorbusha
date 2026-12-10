"""An environment with TEST_* variables for the harness unit tests; it never connects."""

from gorbusha.core.kernel.homes import Home

SAMPLE_PASSWORD = "sample-secret-value"


def sample_url(user: str, port: int, *, host: str = "127.0.0.1", database: str = "") -> str:
    """A test database URL in the application's format."""
    name = database or "gorbusha_test"
    return f"postgresql://{user}:{SAMPLE_PASSWORD}@{host}:{port}/{name}"


def sample_environ(**overrides: str) -> dict[str, str]:
    """A full TEST_* set with F3's local ports; `overrides` replaces or adds variables."""
    ports = {Home.RU: (16432, 15432), Home.EU: (16433, 15433)}
    environ = {
        "TEST_DATABASE_SLOTS": "8",
        "TEST_VALKEY_URL": f"redis://:{SAMPLE_PASSWORD}@127.0.0.1:16379",
        "TEST_REDIS_CACHE_URL": f"redis://:{SAMPLE_PASSWORD}@127.0.0.1:16380",
    }
    for home, (application_port, migration_port) in ports.items():
        prefix = f"TEST_HOME_{home.name}_"
        environ |= {
            f"{prefix}S3_ENDPOINT_URL": "http://127.0.0.1:18333",
            f"{prefix}S3_REGION": "local",
            f"{prefix}S3_BUCKET": f"gorbusha-{home.value}",
            f"{prefix}S3_ACCESS_KEY_ID": "local-s3-access",
            f"{prefix}S3_SECRET_ACCESS_KEY": SAMPLE_PASSWORD,
        }
        environ[f"TEST_HOME_{home.name}_DATABASE_URL"] = sample_url(
            "gorbusha_app", application_port
        )
        environ[f"TEST_HOME_{home.name}_MIGRATION_DATABASE_URL"] = sample_url(
            "gorbusha_migrator", migration_port
        )
    environ.update(overrides)
    return environ
