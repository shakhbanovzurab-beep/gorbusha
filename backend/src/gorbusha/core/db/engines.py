"""The engine of one process: exactly one connection pool to the database (§14 rule 2).

The application reaches the PostgreSQL database through PgBouncer in transaction mode
(ADR 0001), so nothing may outlive a transaction on a server connection. psycopg runs
every statement unprepared (`prepare_threshold=None`): Parse, Bind and Execute leave in
one message, so a statement costs one round trip and no named statement is left on a
server connection that the next client reuses (ADR 0013).
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import timedelta
from types import MappingProxyType
from typing import Final, Self

from opentelemetry.sdk.trace import TracerProvider
from pydantic import SecretStr
from sqlalchemy import make_url
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from gorbusha.core.config.roles import ProcessRole
from gorbusha.core.db.connection import connecting_within
from gorbusha.core.db.tracing import trace_statements

DRIVER: Final = "postgresql+psycopg"
CONNECT_TIMEOUT_SECONDS: Final = 5
# Меньше idle-таймаута серверов и пулеров провайдеров: соединение обновляется раньше,
# чем его закроют на той стороне (урок черновика: pre-ping стоил 45 мс на каждое взятие).
POOL_RECYCLE_SECONDS: Final = 600
# Мёртвое соединение по частной сети обнаруживается за ≈ 60 с, а не после таймаута ОС. Пока свои
# данные не подтверждены, ядро keepalive не шлёт: их предел — tcp_user_timeout (в миллисекундах).
TCP_LIMITS: Final = MappingProxyType(
    {
        "keepalives": 1,
        "keepalives_idle": 30,
        "keepalives_interval": 10,
        "keepalives_count": 3,
        "tcp_user_timeout": 15_000,
    }
)


@dataclass(frozen=True, slots=True)
class DatabaseProfile:
    """Pool and time limits of one process role (target architecture §4.3)."""

    pool_size: int
    statement_timeout: timedelta
    pool_timeout: timedelta = timedelta(seconds=2)
    # Обходы по всем тенантам под ролью gorbusha_sweeper — у воркеров и планировщика
    # (ADR 0053 п. 2).
    sweeps: bool = False
    # Обход только на чтение: инженерная команда агента листает оценочные случаи, ничего не меняя.
    sweeps_read_only: bool = False


DATABASE_PROFILES: Final[Mapping[ProcessRole, DatabaseProfile]] = MappingProxyType(
    {
        ProcessRole.API: DatabaseProfile(pool_size=10, statement_timeout=timedelta(seconds=10)),
        ProcessRole.WS: DatabaseProfile(pool_size=10, statement_timeout=timedelta(seconds=10)),
        ProcessRole.WORKERS: DatabaseProfile(
            pool_size=5, statement_timeout=timedelta(seconds=60), sweeps=True
        ),
        ProcessRole.SCHEDULER: DatabaseProfile(
            pool_size=2, statement_timeout=timedelta(seconds=10), sweeps=True
        ),
        # Разовые команды ИИ: пересборка читает суммы месяца.
        ProcessRole.AI: DatabaseProfile(pool_size=1, statement_timeout=timedelta(seconds=60)),
        # Разовые команды аккаунтов: несколько коротких запросов.
        ProcessRole.IDENTITY: DatabaseProfile(pool_size=1, statement_timeout=timedelta(seconds=10)),
        # Оценка Leo: ходы идут, как у воркера агента, по нескольку разом; оценочные случаи людей
        # листаются обходом только на чтение (ADR 0053 п. 2, поправка владельца 2026-10-26).
        ProcessRole.AGENT: DatabaseProfile(
            pool_size=5,
            statement_timeout=timedelta(seconds=60),
            sweeps=True,
            sweeps_read_only=True,
        ),
        # Команды слоя решений: ревизии и состояния политик, счёт теневых решений — обходом
        # только на чтение (в записях нет id человека).
        ProcessRole.DECISIONS: DatabaseProfile(
            pool_size=2,
            statement_timeout=timedelta(seconds=60),
            sweeps=True,
            sweeps_read_only=True,
        ),
        # Пересборка витрин: читает базу и пишет производные строки обходом.
        ProcessRole.ANALYTICS: DatabaseProfile(
            pool_size=2, statement_timeout=timedelta(minutes=5), sweeps=True
        ),
        # Перешифровка секретов: строки ищет обход только на чтение, пишет скоуп владельца.
        ProcessRole.SECRETS: DatabaseProfile(
            pool_size=1,
            statement_timeout=timedelta(seconds=60),
            sweeps=True,
            sweeps_read_only=True,
        ),
    }
)


def database_profile(role: ProcessRole) -> DatabaseProfile:
    """The profile of a long-running role; `migrate` works over its own direct connections."""
    profile = DATABASE_PROFILES.get(role)
    if profile is None:
        message = f"у роли {role} нет пулов приложения: миграции идут своими соединениями"
        raise ValueError(message)
    return profile


def engine_options(role: ProcessRole, profile: DatabaseProfile) -> dict[str, object]:
    """Pool and driver options of a role's engine: bounded, failing fast, nothing prepared."""
    return {
        "pool_size": profile.pool_size,
        "max_overflow": 0,
        "pool_timeout": profile.pool_timeout.total_seconds(),
        "pool_recycle": POOL_RECYCLE_SECONDS,
        "pool_pre_ping": False,
        # Значения параметров не попадают ни в текст исключения, ни в логи SQLAlchemy.
        "hide_parameters": True,
        "connect_args": {
            "prepare_threshold": None,
            "connect_timeout": CONNECT_TIMEOUT_SECONDS,
            "application_name": f"gorbusha-{role.value}",
            **TCP_LIMITS,
            # Дедлайн на стороне клиента: замолчавшая база не держит соединение пула бесконечно.
            "async_creator_fn": connecting_within(profile.statement_timeout),
        },
    }


def build_engine(url: SecretStr, role: ProcessRole, profile: DatabaseProfile) -> AsyncEngine:
    """An engine with a bounded pool that fails fast instead of queueing requests."""
    return create_async_engine(
        make_url(url.get_secret_value()).set(drivername=DRIVER), **engine_options(role, profile)
    )


class Databases:
    """The engine of the one database in this process and the sessions opened on it."""

    def __init__(self, engine: AsyncEngine, profile: DatabaseProfile) -> None:
        self.profile = profile
        self._engine = engine
        self._sessions = async_sessionmaker(engine, expire_on_commit=False)

    @classmethod
    def create(
        cls,
        url: SecretStr,
        role: ProcessRole,
        *,
        profile: DatabaseProfile | None = None,
        tracer_provider: TracerProvider | None = None,
    ) -> Self:
        """The engine from the application-role address of the settings."""
        chosen = profile or database_profile(role)
        engine = build_engine(url, role, chosen)
        if tracer_provider is not None:
            trace_statements(engine, tracer_provider)
        return cls(engine, chosen)

    def engine(self) -> AsyncEngine:
        """The database's engine."""
        return self._engine

    def sessions(self) -> async_sessionmaker[AsyncSession]:
        """The session factory; `Transactions` is the way to open one."""
        return self._sessions

    async def dispose(self) -> None:
        """Close every pooled connection."""
        await self._engine.dispose()
