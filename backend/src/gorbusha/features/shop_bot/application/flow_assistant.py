"""The public AI assistant inside the showcase."""

from dataclasses import dataclass
from datetime import timedelta

from gorbusha.core.kv.rate_limits import RateLimit, RateLimiter
from gorbusha.features.shop_bot.application.assistant import ShopAssistant
from gorbusha.features.shop_bot.application.catalog import CatalogQuery, ShopCatalog
from gorbusha.features.shop_bot.application.context import Turn
from gorbusha.features.shop_bot.application.customers import ShopCustomers
from gorbusha.features.shop_bot.application.reply import reply, send
from gorbusha.features.shop_bot.application.screens import ai_answer, ai_consent
from gorbusha.features.shop_bot.application.sessions import ShopSessions

CONSENT = "ai:yes"
SEARCH_PROMPT = "Напишите, что ищете — найду по каталогу и с помощью AI."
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

    async def search(self, turn: Turn) -> None:
        """The menu's search: lexical first, the model widens the net when configured."""
        if self._assistant is None or not self._assistant.configured:
            await self._sessions.set(turn.home, turn.account_id, turn.update.user.id, "browse")
            await send(turn, "Напишите, что ищете: товар, бренд или «до 20000».")
            return
        if not turn.customer.ai_consented:
            text, keyboard = ai_consent()
            await reply(turn, text, keyboard)
            return
        await self._question_mode(turn, SEARCH_PROMPT)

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
        await self._customers.consent_ai(turn.home, turn.account_id, turn.customer.id)
        await self._question_mode(turn)

    async def question(self, turn: Turn, text: str) -> None:
        if self._assistant is None or not self._assistant.configured:
            await send(turn, "Ассистент пока не настроен.")
            return
        if not await self._limiter_allowed(turn):
            await send(turn, "Слишком много запросов к AI. Попробуйте позже.")
            return
        page = await self._catalog.search(
            turn.home, turn.account_id, turn.kind, text, limit=CANDIDATES
        )
        products = page.items
        if not products:
            fallback = await self._catalog.page(
                turn.home,
                turn.account_id,
                CatalogQuery(turn.kind, None, "", None, CANDIDATES),
            )
            products = fallback.items
        answer = await self._assistant.answer(
            effect_key=f"shop_bot.ai.{turn.account_id}.{turn.update.update_id}",
            shop_name=turn.settings.title or turn.account.name,
            question=text,
            products=products,
        )
        # Состояние снимается после ответа: сбой модели оставляет режим ассистента для повтора.
        await self._sessions.clear(turn.home, turn.account_id, turn.update.user.id)
        if answer is None:
            await send(turn, "Ассистент временно недоступен. Попробуйте поиск.")
            return
        text_out, keyboard = ai_answer(answer, products)
        await reply(turn, text_out, keyboard)

    async def _question_mode(
        self, turn: Turn, prompt: str = "Напишите, что ищете: товар, бренд или задачу."
    ) -> None:
        await self._sessions.set(turn.home, turn.account_id, turn.update.user.id, "ai")
        await send(turn, prompt)

    async def _limiter_allowed(self, turn: Turn) -> bool:
        if self._limiter is None:
            return True
        subject = f"{turn.account_id}:{turn.update.user.id}"
        decision = await self._limiter.check(
            RateLimit("shop_ai", self._daily, timedelta(days=1), self._daily), subject
        )
        return decision.allowed
