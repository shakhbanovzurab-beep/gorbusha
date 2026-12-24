"""Core's objectives and invariant monitors, and every owner's rules (§16.3, §16.4).

Core owns what no slice owns: the cabinet API's read latency and the monitors of the
platform's own machinery — unknown tasks, stale outbox, dead letters, provider calls
without a cost row. Each slice declares its own on its `FeatureModule`.
"""

from collections.abc import Mapping, Sequence

from gorbusha.core.crypto.reencryption import UNDECRYPTABLE
from gorbusha.core.features import FeatureModule
from gorbusha.core.observability.objectives import (
    InvariantMonitor,
    Journey,
    LatencyRatio,
    NeverIncreases,
    ServiceLevelObjective,
    StaysAtMost,
)
from gorbusha.core.observability.rule_files import OwnerRules
from gorbusha.core.web.http_metrics import DURATION_METRIC

CORE = "core"
CABINET_API = Journey("cabinet_api", "Кабинет: скорость открытия страниц")
# Порог цели задержки §16.3 — граница корзины HTTP-гистограммы (core/web/http_metrics.py).
LATENCY_THRESHOLD = "0.3"
# Потоки событий (SSE): соединение открыто, пока открыта страница, и его длительность — не
# скорость ответа. Полноту списка проверяет tests/composition/test_public_routes.py.
STREAM_ROUTES = (
    "/v1/admin/agent/runs/{run_id}/events",
    "/v1/agent/runs/{run_id}/events",
    "/v1/mail/events",
    "/v1/orders/events",
)
WITHOUT_STREAMS = ",".join(f'http_route!="{route}"' for route in STREAM_ROUTES)
# Чтения кабинета — GET-запросы API без потоков событий (§16.3).
CABINET_READS = f'http_request_method="GET",{WITHOUT_STREAMS}'

CORE_OBJECTIVES: tuple[ServiceLevelObjective, ...] = (
    ServiceLevelObjective(
        name="cabinet_reads_latency",
        journey=CABINET_API,
        summary="Кабинет открывается медленно",
        promise="95 % страниц и данных кабинета загружаются быстрее 0,3 секунды",
        target=0.95,
        indicator=LatencyRatio(DURATION_METRIC, CABINET_READS, LATENCY_THRESHOLD),
    ),
)

CORE_MONITORS: tuple[InvariantMonitor, ...] = (
    InvariantMonitor(
        name="unknown_task_dropped",
        invariant="§14 rule 9",
        summary="Фоновая работа потерялась: сервер получил задачу, которую не умеет выполнять",
        explanation=(
            "Сервер выбросил фоновую задачу, потому что ни один обработчик её не знает. "
            "Обычно так бывает, когда новая версия выложена в неправильном порядке. Работа "
            "этой задачи — письмо, обработка, синхронизация — не выполнена."
        ),
        condition=NeverIncreases("gorbusha_task_unknown_total"),
    ),
    InvariantMonitor(
        name="outbox_event_stale",
        invariant="events delivered",
        summary="Внутренние сообщения сервиса застряли больше чем на 5 минут",
        explanation=(
            "Когда в сервисе что-то происходит (например, человек зарегистрировался), об этом"
            " рассылается внутреннее сообщение, и по нему выполняется связанная работа. "
            "Сейчас такое сообщение ждёт отправки дольше 5 минут — связанная работа не "
            "происходит."
        ),
        condition=StaysAtMost("gorbusha_outbox_oldest_age_seconds", 300),
    ),
    InvariantMonitor(
        name="dead_letter_present",
        invariant="inv-8",
        summary="Фоновые задачи не выполнились и отложены до ручного разбора",
        explanation=(
            "Задача пять раз подряд закончилась ошибкой, и сервер перестал её повторять. Сама"
            " она уже не выполнится: её нужно разобрать и перезапустить вручную."
        ),
        condition=StaysAtMost("gorbusha_task_dead_letter_entries"),
    ),
    InvariantMonitor(
        name="provider_call_without_cost_row",
        invariant="inv-9",
        summary="Запрос к ИИ прошёл, но его стоимость не записалась",
        explanation=(
            "Сервис обратился к провайдеру ИИ, а запись о стоимости этого обращения не "
            "сохранилась. Наши расходы на ИИ сейчас занижены."
        ),
        condition=NeverIncreases("gorbusha_ai_calls_without_cost_row_total"),
    ),
    InvariantMonitor(
        name="billed_call_without_cost_row",
        invariant="inv-9",
        summary="Провайдер ИИ насчитал запросы, которых нет в наших расходах",
        explanation=(
            "Ежечасная сверка нашла обращения к ИИ, за которые провайдер берёт деньги, а у "
            "нас о них нет записей. Наши расходы на ИИ занижены."
        ),
        condition=StaysAtMost("gorbusha_ai_cost_rows_missing"),
    ),
    InvariantMonitor(
        name="secret_undecryptable",
        invariant="ADR 0127",
        summary="Сохранённый секрет не расшифровывается",
        explanation=(
            "Еженедельная проверка нашла в базе пароль, токен или сообщение, которые не открывает "
            "ни один ключ шифрования. То, что ими пользуется, — почта, бот, подключённый сервис, "
            "переписка — у этих людей не работает. Обычно это значит, что старый ключ убрали "
            "раньше, чем закончилась перешифровка."
        ),
        condition=StaysAtMost(UNDECRYPTABLE),
    ),
)


def declared_rules(features: Sequence[FeatureModule]) -> Mapping[str, OwnerRules]:
    """Every owner's declarations: core's and each slice's."""
    owners = {CORE: OwnerRules(CORE_OBJECTIVES, CORE_MONITORS)}
    for feature in features:
        owners[feature.name] = OwnerRules(feature.objectives, feature.monitors)
    return owners
