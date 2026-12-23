"""Core's dashboards and every dashboard rendered to files (§16.5, F5 plan step 7).

Core owns what no slice owns: the processes of the platform, the database and Valkey
(`data_dashboards.py`) and the AI providers. Journeys and invariant monitors get theirs
from the declarations (`core/observability/dashboards.py`). Everything the owner reads is
plain Russian.
"""

import json
from collections.abc import Sequence
from typing import Any

from gorbusha.composition.ai_dashboard import providers
from gorbusha.composition.data_dashboards import HTTP, P95_NOTE, POOLS, database, p95, queue_store
from gorbusha.composition.decisions_dashboard import decisions
from gorbusha.composition.objectives import WITHOUT_STREAMS, declared_rules
from gorbusha.core.features import FeatureModule
from gorbusha.core.observability.dashboards import invariants_dashboard, journey_dashboards
from gorbusha.core.observability.grafana import (
    MEGABYTES,
    MILLISECONDS,
    MINUTES,
    PER_MINUTE,
    PIECES,
    SECONDS,
    Chart,
    Panel,
    Series,
    dashboard,
    row,
)

ROLES = {
    "api": "API",
    "ws": "живые соединения",
    "workers": "фоновые задачи",
    "scheduler": "планировщик",
}
QUEUES = {"critical": "срочные", "default": "обычные", "bulk": "массовые", "meeting": "встречи"}


def api_panels() -> list[Panel]:
    """The API's requests per minute and how fast it answers."""
    return [
        row("API: запросы людей"),
        Chart(
            "Запросы в минуту",
            "Сколько запросов к API приходит и сколько из них заканчиваются ошибкой сервера.",
            PER_MINUTE,
            [
                Series("всего", f'sum(rate({HTTP}_count{{job="api"}}[5m])) * 60'),
                Series(
                    "с ошибкой сервера",
                    f'sum(rate({HTTP}_count{{job="api",error_type!=""}}[5m])) * 60',
                ),
            ],
        ).panel(),
        Chart(
            "Время ответа API: 95 % быстрее этой линии",
            P95_NOTE,
            SECONDS,
            [Series("95 % быстрее", p95(f'job="api",{WITHOUT_STREAMS}'))],
            exemplars=True,
        ).panel(),
    ]


def role_panels() -> list[Panel]:
    """Every role's event loop lag and memory."""
    return [
        row("Все процессы"),
        Chart(
            "Задержка процессов: 99 % короче этой линии",
            "Насколько процесс опаздывает с работой, потому что занят. Пунктир — 100 мс: "
            "дольше — процесс перегружен или что-то его блокирует.",
            MILLISECONDS,
            [
                Series(
                    name,
                    "histogram_quantile(0.99, sum by (le) (rate("
                    f'gorbusha_event_loop_lag_seconds_bucket{{job="{role}"}}[5m]))) * 1000',
                )
                for role, name in ROLES.items()
            ],
            limit=100,
        ).panel(),
        Chart(
            "Память процессов",
            "Сколько памяти занимают все процессы каждой роли вместе.",
            MEGABYTES,
            [
                Series(name, f'sum(process_resident_memory_bytes{{job="{role}"}}) / 1048576')
                for role, name in ROLES.items()
            ],
        ).panel(),
    ]


def task_panels() -> list[Panel]:
    """Background tasks: outcomes, the queues' oldest task and depth, the pools."""
    return [
        row("Фоновые задачи"),
        Chart(
            "Фоновые задачи в минуту",
            "Сколько задач выполнилось, ушло на повтор после ошибки и было отложено до ручного "
            "разбора.",
            PER_MINUTE,
            [
                Series(name, f'sum(rate(gorbusha_task_runs_total{{outcome="{outcome}"}}[5m])) * 60')
                for outcome, name in (
                    ("succeeded", "выполнено"),
                    ("retried", "на повтор"),
                    ("dead_lettered", "отложено"),
                )
            ],
        ).panel(),
        Chart(
            "Самая старая задача в очереди",
            "Сколько минут ждёт самая старая задача каждой очереди. Пунктир — 10 минут: дольше — "
            "приходит тикет.",
            MINUTES,
            [
                Series(name, f'max(gorbusha_task_queue_oldest_age_seconds{{queue="{queue}"}}) / 60')
                for queue, name in QUEUES.items()
            ],
            limit=10,
        ).panel(),
        Chart(
            "Задач в очереди",
            "Сколько задач ждёт выполнения в каждой очереди.",
            PIECES,
            [
                Series(name, f'max(gorbusha_task_queue_depth{{queue="{queue}"}})')
                for queue, name in QUEUES.items()
            ],
        ).panel(),
        # Ход ждёт секунды, а не минуты: у очереди ходов Leo своя шкала (AG-D12).
        Chart(
            "Ход Leo ждёт воркер",
            "Сколько секунд ждёт самый старый ход Leo, которого ещё не взял воркер ходов: эти "
            "секунды человек видит до первого слова ответа.",
            SECONDS,
            [Series("ходы Leo", 'max(gorbusha_task_queue_oldest_age_seconds{queue="agent"})')],
        ).panel(),
        POOLS.panel(),
    ]


def processes() -> dict[str, Any]:
    """Processes of the plane: the API, every role, background tasks, queues, pools."""
    return dashboard(
        "process-roles",
        "Процессы сервера",
        "Как работают процессы сервера и их очереди.",
        [*api_panels(), *role_panels(), *task_panels()],
    )


def rendered_dashboards(features: Sequence[FeatureModule]) -> dict[str, str]:
    """File name → JSON of every dashboard: core's, each journey's, the invariant monitors'."""
    owners = declared_rules(features).values()
    objectives = [slo for owner in owners for slo in owner.objectives]
    monitors = [monitor for owner in owners for monitor in owner.monitors]
    tracked = [latency for feature in features for latency in feature.tracked]
    boards = {
        **journey_dashboards(objectives, tracked),
        "invariant-monitors": invariants_dashboard(monitors),
        "process-roles": processes(),
        "database": database(),
        "queue-store": queue_store(),
        "ai-providers": providers(),
        "leo-decisions": decisions(),
    }
    return {
        f"{uid}.json": json.dumps(board, indent=2, ensure_ascii=False) + "\n"
        for uid, board in sorted(boards.items())
    }
