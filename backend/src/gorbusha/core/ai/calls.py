"""Who pays for a model call, why it is made and which model it goes to (F6 plan §3.3).

Every call carries a `CallContext`: the account and company it is made for — or a platform
account when no user stands behind it — its effect key, its feature, its class and origin.
The effect key names the effect, not the request: a retried request, a redelivered task or
a repeated pipeline stage pass the same key, and the call is then recorded once (inv-9).
Value types only: no framework, driver or client (ADR 0034 point 4).
"""

import re
from dataclasses import dataclass
from datetime import timedelta
from enum import StrEnum
from typing import Final

from gorbusha.core.ai.requests import ReasoningEffort
from gorbusha.core.kernel.tenancy import TenancyScope

FEATURE_NAME: Final = re.compile(r"[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)*")
EFFECT_KEY_MAX_LENGTH: Final = 200


class CallClass(StrEnum):
    """What money may do to a call (F6-C4, inv-13)."""

    # Встреча, обычная расшифровка и разметка спикеров: учитываются, деньгами не останавливаются.
    ESSENTIAL = "essential"
    STANDARD = "standard"
    # Премиальные модели, голос, перевод, картинки: при сбое Valkey закрываются первыми.
    EXPENSIVE = "expensive"


class CallOrigin(StrEnum):
    """Who started the call: the person now, the platform on their behalf, or the platform."""

    INTERACTIVE = "interactive"
    BACKGROUND = "background"
    SYSTEM = "system"


class PlatformAccount(StrEnum):
    """Who pays for a call without a user (F6-C19); platform calls are recorded in the database."""

    LANDING_DEMO = "landing_demo"
    HELP_ASSISTANT = "help_assistant"
    # Leo в админ-панели (ADR 0068 AG-D5): его ходы платит платформа, не человек.
    ADMIN_ASSISTANT = "admin_assistant"
    # Публичный AI-ассистент Telegram-витрины: платит платформа.
    SHOP_ASSISTANT = "shop_assistant"
    # Разбор прайс-листов поставщиков и магазинов: файл читает платформа, не человек.
    PRICE_IMPORT = "price_import"
    SYSTEM = "system"


class Provider(StrEnum):
    """The AI providers the port reaches (§18.2)."""

    # Чат, картинки, эмбеддинги и расшифровка записей с говорящими (ADR 0073).
    OPENROUTER = "openrouter"
    # Потоковая расшифровка живой встречи моделями Realtime (ADR 0043).
    OPENAI = "openai"
    # Gemini Live: синхронный перевод и голосовой ассистент.
    GOOGLE = "google"
    # Распознавание сканов и картинок документов (OCR).
    MISTRAL = "mistral"


@dataclass(frozen=True, slots=True)
class ModelRef:
    """One model of one provider, as the provider names it."""

    provider: Provider
    model: str

    def __post_init__(self) -> None:
        if not 1 <= len(self.model) <= 128:
            message = "имя модели — от 1 до 128 символов"
            raise ValueError(message)


@dataclass(frozen=True, slots=True)
class ModelRoute:
    """The model a caller chose and its same-tier fallbacks, in order (§11.1 of the Leo design).

    `standard` is the model an expensive call takes while the kill switch is engaged, as a
    standard call; without it the expensive call is refused (§3.6).
    """

    primary: ModelRef
    fallbacks: tuple[ModelRef, ...] = ()
    standard: ModelRef | None = None
    # Рассуждение основной модели; запасные и стандартная — как решит их провайдер, иначе
    # уровень включил бы рассуждение модели, что без него отвечает быстрее.
    reasoning: ReasoningEffort | None = None

    @property
    def models(self) -> tuple[ModelRef, ...]:
        """The models in the order they are tried."""
        return (self.primary, *self.fallbacks)


class SpendPeriod(StrEnum):
    """What a caller's spend limit counts: the person's own calls or their Leo's initiative."""

    # Только интерактивные вызовы пользователя (F6-D6); фон Leo считается отдельно (Leo §5.4).
    HOUR = "hour"
    DAY = "day"
    MONTH = "month"
    # Премиальные (expensive) вызовы за месяц: допуск тарифа.
    EXPENSIVE_MONTH = "expensive_month"
    # Фоновая работа Leo за день: инициатива не съедает интерактивную квоту.
    BACKGROUND_DAY = "background_day"


@dataclass(frozen=True, slots=True)
class SpendLimit:
    """A ceiling the caller sets for the user, in micro-USD, from the user's plan."""

    period: SpendPeriod
    micro_usd: int

    def __post_init__(self) -> None:
        if self.micro_usd < 0:
            message = "потолок расходов не отрицателен"
            raise ValueError(message)


@dataclass(frozen=True, slots=True)
class CallContext:
    """Who the call is for, how it is keyed and labelled, and what limits it carries."""

    effect_key: str
    feature: str
    call_class: CallClass
    origin: CallOrigin
    scope: TenancyScope | None = None
    platform_account: PlatformAccount | None = None
    # Согласие на передачу данных провайдерам за границей (nfr-14); пишется в контекст вызова.
    cross_border_consent: bool = False
    deadline: timedelta | None = None
    # Потолки пользователя от вызывающего (тариф из billing); платформенные потолки — в настройках.
    spend_limits: tuple[SpendLimit, ...] = ()
    # Открытый резерв хода Leo: вызовы хода списываются с него, а не резервируют каждый свой.
    reservation: str | None = None

    def __post_init__(self) -> None:
        if not 1 <= len(self.effect_key) <= EFFECT_KEY_MAX_LENGTH:
            message = f"ключ эффекта вызова — от 1 до {EFFECT_KEY_MAX_LENGTH} символов"
            raise ValueError(message)
        if len(self.feature) > 48 or not FEATURE_NAME.fullmatch(self.feature):
            message = "функция вызова — имя в snake_case через точку, до 48 символов"
            raise ValueError(message)
        if (self.scope is None) == (self.platform_account is None):
            message = "вызов оплачивает либо пользователь (scope), либо платформенный аккаунт"
            raise ValueError(message)
        if self.scope is not None and self.scope.user_id is None:
            message = "вызов за пользователя называет его user_id"
            raise ValueError(message)
        if self.deadline is not None and self.deadline <= timedelta(0):
            message = "срок вызова больше нуля"
            raise ValueError(message)

    @property
    def payer_scope(self) -> TenancyScope:
        """The scope the cost row is written in: the user's, or the database for the platform."""
        return self.scope if self.scope is not None else TenancyScope()
