"""The first-run acquaintance and the editable buyer profile."""

from gorbusha.features.shop_bot.application.context import Turn
from gorbusha.features.shop_bot.application.customers import CustomerFacts, ShopCustomers
from gorbusha.features.shop_bot.application.menu_screens import main_menu
from gorbusha.features.shop_bot.application.profile_screens import (
    FIELDS,
    missing_field,
    onboarding_done,
    profile_card,
    profile_prompt,
)
from gorbusha.features.shop_bot.application.reply import reply, send
from gorbusha.features.shop_bot.application.sessions import SessionFacts, ShopSessions
from gorbusha.features.shop_bot.domain.shop import (
    clean_name,
    clean_phone,
    clean_text,
    clean_username,
)


class ProfileFlow:
    """Collects missing profile fields on /start and edits any field from the menu."""

    def __init__(self, customers: ShopCustomers, sessions: ShopSessions) -> None:
        self._customers = customers
        self._sessions = sessions

    async def start(self, turn: Turn) -> bool:
        """Start the welcome acquaintance when data is missing; False when the menu may open."""
        customer = turn.customer
        field = missing_field(customer)
        if field is None:
            return False
        await self._ask(turn, field, customer, welcome=True, editing=False)
        return True

    async def show(self, turn: Turn, data: str) -> None:
        del data
        await self._sessions.clear(turn.account_id, turn.update.user.id)
        customer = await self._fresh(turn)
        text, keyboard = profile_card(customer)
        await reply(turn, text, keyboard)

    async def edit(self, turn: Turn, data: str) -> None:
        field = data.split(":", 1)[1]
        if field not in FIELDS:
            return
        customer = await self._fresh(turn)
        await self._ask(turn, field, customer, editing=True)

    async def step(self, turn: Turn, session: SessionFacts) -> None:
        field = session.state.removeprefix("profile_")
        if field not in FIELDS:
            return
        try:
            value = self._value(field, turn)
        except ValueError:
            text, keyboard = profile_prompt(
                field, await self._fresh(turn), editing=bool(session.payload.get("editing"))
            )
            await reply(turn, f"Проверьте значение.\n\n{text}", keyboard)
            return
        updated = await self._customers.update_profile(
            turn.account_id, turn.customer.id, {field: value}
        )
        customer = updated or await self._fresh(turn)
        if session.payload.get("editing"):
            await self._sessions.clear(turn.account_id, turn.update.user.id)
            text, keyboard = profile_card(customer)
            await reply(turn, text, keyboard)
            return
        missing = missing_field(customer)
        if missing is not None:
            await self._ask(turn, missing, customer, editing=False)
            return
        await self._sessions.clear(turn.account_id, turn.update.user.id)
        await send(turn, onboarding_done(customer))
        text, keyboard = main_menu(turn.settings)
        await reply(turn, text, keyboard)

    async def _ask(
        self,
        turn: Turn,
        field: str,
        customer: CustomerFacts,
        *,
        welcome: bool = False,
        editing: bool = False,
    ) -> None:
        await self._sessions.set(
            turn.account_id,
            turn.update.user.id,
            f"profile_{field}",
            {"editing": editing},
        )
        text, keyboard = profile_prompt(field, customer, welcome=welcome, editing=editing)
        await reply(turn, text, keyboard)

    async def _fresh(self, turn: Turn) -> CustomerFacts:
        return await self._customers.get(turn.account_id, turn.customer.id) or turn.customer

    @staticmethod
    def _value(field: str, turn: Turn) -> str:
        raw = (
            turn.update.phone if field == "phone" and turn.update.phone else turn.update.text or ""
        )
        if field == "name":
            value = clean_name(raw)
            if not value:
                raise ValueError("name")
            return value
        if field == "username":
            return clean_username(raw)
        if field == "phone":
            return clean_phone(raw)
        value = clean_text(raw, 500)
        if not value:
            raise ValueError("address")
        return value
