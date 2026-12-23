"""Dashboards of the servers that keep the data: PostgreSQL and Valkey (§16.5, ADR 0126).

The gauges come from the scheduler (`core/db/monitor.py`, `core/kv/monitor.py`). Every
dashed line is the threshold of a ticket in `tickets-data.yml`.
"""

from typing import Any

from gorbusha.composition.objectives import CABINET_READS
from gorbusha.core.observability.grafana import (
    MEGABYTES,
    MILLISECONDS,
    MINUTES,
    PER_MINUTE,
    PIECES,
    SECONDS,
    SHARE,
    Chart,
    Panel,
    Series,
    dashboard,
    row,
)
from gorbusha.core.observability.tiles import status

HTTP = "http_server_request_duration_seconds"
P95_NOTE = "Точки — отдельные медленные или неудачные запросы: щелчок открывает их путь и журнал."


def p95(selector: str) -> str:
    """The time 95 % of HTTP requests matching `selector` stay under, in seconds."""
    return f"histogram_quantile(0.95, sum by (le) (rate({HTTP}_bucket{{{selector}}}[5m])))"


POOL_SHARE = (
    'max(sum by (instance) (gorbusha_db_pool_connections{state="in_use"})'
    " / sum by (instance) (gorbusha_db_pool_capacity))"
)


POOLS = Chart(
    "Занятость подключений к базам",
    "Какая часть подключений к базе занята — у самого загруженного процесса. Пунктир — 70 %: "
    "больше — приходит тикет.",
    SHARE,
    [Series("База", POOL_SHARE)],
    limit=0.7,
)

MEGABYTE = "1e6"
QUEUE_SERVER = '{server="valkey"}'


def database() -> dict[str, Any]:
    """The database: reachable, how far, how fast for people, pools, the outbox."""
    panels: list[Panel] = [
        status(
            "База данных не отвечает",
            "Проверка соединения изнутри сервера. «Да ✗» — люди получают ошибки.",
            '1 - (max(probe_success{probe="database"}) or vector(0))',
            size=(12, 5),
        ),
        Chart(
            "Время соединения с базой",
            "Сколько занимает соединение сервера с базой по частной сети. "
            "Пунктир — 250 мс: дольше — приходит тикет.",
            MILLISECONDS,
            [Series("База", 'max(probe_duration_seconds{probe="database"}) * 1000')],
            limit=250,
        ).panel(),
        Chart(
            "Скорость кабинета: 95 % ответов быстрее этой линии",
            "Пунктир — обещанные 0,3 секунды. " + P95_NOTE,
            SECONDS,
            [Series("Кабинет", p95(CABINET_READS))],
            limit=0.3,
            exemplars=True,
        ).panel(),
        POOLS.panel(),
        Chart(
            "Самое старое неотправленное внутреннее сообщение",
            "Сколько минут ждёт отправки самое старое внутреннее сообщение базы. "
            "Пунктир — 5 минут: дольше — приходит срочное сообщение.",
            MINUTES,
            [Series("База", "max(gorbusha_outbox_oldest_age_seconds) / 60")],
            limit=5,
        ).panel(),
        *lock_and_size_panels(),
    ]
    return dashboard(
        "database",
        "База данных",
        "Доступность и скорость базы, где хранятся данные людей.",
        panels,
    )


def lock_and_size_panels() -> list[Panel]:
    """The server itself: connections, locks, slow statements and size."""
    return [
        row("Сервер базы"),
        Chart(
            "Соединения сервера базы",
            "Сколько соединений открыто и сколько сервер принимает всего. Больше 80 % предела — "
            "приходит тикет.",
            PIECES,
            [
                Series("открыто", "max(gorbusha_db_connections)"),
                Series("предел", "max(gorbusha_db_connections_limit)"),
            ],
        ).panel(),
        Chart(
            "Ожидание чужой блокировки",
            "Сколько секунд ждёт дольше всех ждущий запрос. Пунктир — 30 секунд: дольше — "
            "приходит тикет.",
            SECONDS,
            [Series("Ожидание", "max(gorbusha_db_lock_wait_seconds)")],
            limit=30,
        ).panel(),
        Chart(
            "Медленные запросы к базе",
            "Сколько запросов в минуту выполнялись дольше полусекунды. Их тексты — в журнале, "
            "строка «Медленный запрос к базе».",
            PER_MINUTE,
            [Series("Запросы", "sum(rate(gorbusha_db_slow_statements_total[5m])) * 60")],
        ).panel(),
        Chart(
            "Размер базы",
            "Сколько места занимает база. Пунктир — 4 ГБ: больше — приходит тикет.",
            MEGABYTES,
            [Series("База", f"max(gorbusha_db_size_bytes) / {MEGABYTE}")],
            limit=4000,
        ).panel(),
    ]


def queue_store() -> dict[str, Any]:
    """Valkey with the tasks and locks: alive, replicated, how full, who got no answer."""
    panels: list[Panel] = [
        status(
            "Сервер очередей не отвечает",
            "Последний замер планировщика. «Да ✗» — фоновые задачи не ставятся.",
            f"1 - (max(gorbusha_valkey_up{QUEUE_SERVER}) or vector(0))",
        ),
        status(
            "Очереди не пишутся на диск",
            "«Да ✗» — сервер отклоняет новые задачи, пока запись на диск не пройдёт.",
            f"1 - min(gorbusha_valkey_persistence_ok{QUEUE_SERVER})",
        ),
        status(
            "Нет запасного сервера очередей",
            "«Да ✗» — если основной сервер откажет, заменить его будет некому.",
            f"clamp_min(1 - max(gorbusha_valkey_replicas_online{QUEUE_SERVER}), 0)",
        ),
        Chart(
            "Память сервера очередей",
            "Какая часть разрешённой памяти занята. Пунктир — 70 %: больше — приходит тикет.",
            SHARE,
            [
                Series(
                    "Память",
                    f"max(gorbusha_valkey_memory_bytes{QUEUE_SERVER})"
                    f" / max(gorbusha_valkey_memory_limit_bytes{QUEUE_SERVER})",
                )
            ],
            limit=0.7,
        ).panel(),
        Chart(
            "Обращения без ответа",
            "Сколько обращений к серверу очередей в минуту не получили ответа вовремя.",
            PER_MINUTE,
            [
                Series("постановка задач", "sum(rate(gorbusha_task_send_failures_total[5m])) * 60"),
                Series(
                    "чтение очередей", "sum(rate(gorbusha_task_valkey_failures_total[5m])) * 60"
                ),
                Series("блокировки", "sum(rate(gorbusha_lock_outages_total[5m])) * 60"),
            ],
        ).panel(),
        Chart(
            "Отставание запасного сервера",
            "Сколько мегабайт изменений запасной сервер ещё не получил. Пунктир — 1 МБ: "
            "больше — приходит тикет.",
            MEGABYTES,
            [
                Series(
                    "Отставание",
                    f"max(gorbusha_valkey_replica_lag_bytes{QUEUE_SERVER}) / {MEGABYTE}",
                )
            ],
            limit=1,
        ).panel(),
        Chart(
            "Живые часовые",
            "Сколько из трёх часовых отвечают. Двое нужны, чтобы заменить упавший сервер очередей.",
            PIECES,
            [Series("Часовые", f"max(gorbusha_valkey_sentinels_answering{QUEUE_SERVER})")],
        ).panel(),
    ]
    return dashboard(
        "queue-store",
        "Очереди и блокировки",
        "Сервер, в котором живут фоновые задачи, блокировки и состояние звонков.",
        panels,
    )
