"""The public AI assistant inside the showcase."""

from dataclasses import dataclass
from datetime import timedelta

from gorbusha.core.kv.rate_limits import RateLimit, RateLimiter
from gorbusha.features.shop_bot.application.assistant import ShopAssistant
from gorbusha.features.shop_bot.application.catalog import ShopCatalog
from gorbusha.features.shop_bot.application.context import Turn
from gorbusha.features.shop_bot.application.customers import ShopCustomers
from gorbusha.features.shop_bot.application.reply import reply, send
from gorbusha.features.shop_bot.application.screens import ai_answer, ai_consent, product_card
from gorbusha.features.shop_bot.application.search_mode import (
    EXIT_KEYBOARD,
    SEARCH_PROMPT,
    with_exit,
)
from gorbusha.features.shop_bot.application.search_plan import extreme_label, parse_search_plan
from gorbusha.features.shop_bot.application.sessions import ShopSessions

CONSENT = "ai:yes"
CANDIDATES = 24


@dataclass(frozen=True, slots=True)
class AssistantParts:
    assistant: ShopAssistant | None
    catalog: ShopCatalog
    customers: ShopCustomers
    sessions: ShopSessions
    limiter: RateLimiter | None
    daily: int


class AssistantFlow:
    """Consent first, then one model answer over the matching goods."""

    def __init__(self, parts: AssistantParts) -> None:
        self._assistant = parts.assistant
        self._catalog = parts.catalog
        self._customers = parts.customers
        self._sessions = parts.sessions
        self._limiter = parts.limiter
        self._daily = parts.daily

    def active(self, turn: Turn) -> bool:
        """Whether a search query should go through the model."""
        return (
            self._assistant is not None
            and self._assistant.configured
            and turn.customer.ai_consented
        )

    async def search(self, turn: Turn) -> None:
        """Enter the persistent search mode; the model widens the net when configured."""
        await self._sessions.set(turn.account_id, turn.update.user.id, "browse", {"search": True})
        if (
            self._assistant is not None
            and self._assistant.configured
            and not turn.customer.ai_consented
        ):
            text, keyboard = ai_consent()
            await reply(turn, text, keyboard)
            return
        await self._question_mode(turn)

    async def ask(self, turn: Turn, data: str) -> None:
        del data
        if self._assistant is None or not self._assistant.configured:
            await send(turn, "Ассистент пока не настроен. Воспользуйтесь поиском.")
            return
        if not turn.customer.ai_consented:
            text, keyboard = ai_consent()
            await reply(turn, text, keyboard)
            return
        await self._question_mode(turn)

    async def consent(self, turn: Turn, data: str) -> None:
        if data != CONSENT:
            return
        await self._customers.consent_ai(turn.account_id, turn.customer.id)
        await self._question_mode(turn)

    async def question(self, turn: Turn, text: str) -> None:
        if self._assistant is None or not self._assistant.configured:
            await send(turn, "Ассистент пока не настроен.")
            return
        await self._sessions.set(turn.account_id, turn.update.user.id, "browse", {"search": True})
        plan = parse_search_plan(text)
        page = await self._catalog.search(turn.account_id, turn.kind, text, limit=CANDIDATES)
        products = page.items
        if plan.extreme:
            if not products:
                await send(
                    turn,
                    "По запросу ничего не нашлось. Уточните название или бренд.",
                    EXIT_KEYBOARD,
                )
                return
            product = products[0]
            card, keyboard = product_card(product, back="catalog")
            await reply(
                turn, f"<b>{extreme_label(plan)} по запросу</b>\n\n{card}", with_exit(keyboard)
            )
            return
        if not products:
            await send(
                turn,
                "По запросу ничего не нашлось. Уточните название, бренд или модель.",
                EXIT_KEYBOARD,
            )
            return
        if not await self._limiter_allowed(turn):
            await send(turn, "Слишком много запросов к AI. Попробуйте позже.")
            return
        answer = await self._assistant.answer(
            effect_key=f"shop_bot.ai.{turn.account_id}.{turn.update.update_id}",
            shop_name=turn.settings.title,
            question=text,
            products=products,
        )
        if answer is None:
            await send(turn, "Ассистент временно недоступен. Попробуйте поиск.")
            return
        text_out, keyboard = ai_answer(answer, products)
        await reply(turn, text_out, with_exit(keyboard))

    async def _question_mode(self, turn: Turn, prompt: str = SEARCH_PROMPT) -> None:
        await self._sessions.set(turn.account_id, turn.update.user.id, "browse", {"search": True})
        await send(turn, prompt, EXIT_KEYBOARD)

    async def _limiter_allowed(self, turn: Turn) -> bool:
        if self._limiter is None:
            return True
        subject = f"{turn.account_id}:{turn.update.user.id}"
        decision = await self._limiter.check(
            RateLimit("shop_ai", self._daily, timedelta(days=1), self._daily), subject
        )
        return decision.allowed
