"""The spend screen's totals and the features shown as their own lines (Admin > AI models)."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Final

from gorbusha.core.ai.spend.reports import SummaryRow

ZERO: Final = Decimal(0)
# Голосовой режим Leo пишет расход под этой функцией (capture, Google Live).
VOICE_FEATURE: Final = "capture.voice"
# Разбор прайс-листов поставщиков и магазинов (catalog): своя строка, не в строках моделей.
PRICE_IMPORT_FEATURE: Final = "catalog.price_import"


def feature_spend(features: Sequence[SummaryRow], key: str) -> tuple[Decimal, int]:
    """A feature's month: its money and its calls, zero when it made none."""
    row = next((item for item in features if item.key == key), None)
    return (row.cost_usd, row.calls) if row is not None else (ZERO, 0)


@dataclass(frozen=True, slots=True)
class Spend:
    """The platform's AI spend, USD, by the business calendar."""

    today: Decimal
    month: Decimal
    forecast_month: Decimal
    tokens_in_month: int
    tokens_out_month: int
    requests_month: int
    outside_spend: Decimal
    outside_requests: int
    # Голос Leo через Google Live: деньги и минуты сессий за месяц (одна строка расхода — минута).
    voice_spend: Decimal
    voice_minutes: int
    # Импорт прайсов: деньги и вызовы модели за месяц; в строках моделей их нет.
    import_spend: Decimal
    import_requests: int
    daily: tuple[tuple[date, Decimal], ...]
