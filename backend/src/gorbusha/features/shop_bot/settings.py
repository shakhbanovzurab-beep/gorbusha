"""The showcase's AI assistant model (`SHOP_BOT_AI_*`)."""

from gorbusha.core.ai.calls import ModelRef, ModelRoute, Provider
from gorbusha.core.config.sections import SettingsSection


class ShopBotSettings(SettingsSection):
    """Which OpenRouter model answers the public showcase assistant."""

    # Без модели ассистент отвечает «пока не настроен», а поиск работает сам.
    shop_bot_ai_model: str | None = None
    shop_bot_ai_fallback_model: str | None = None
    # Сколько вопросов один покупатель может задать ассистенту за сутки.
    shop_bot_ai_daily_requests: int = 20

    def route(self) -> ModelRoute | None:
        if not self.shop_bot_ai_model:
            return None
        fallbacks = (
            (ModelRef(Provider.OPENROUTER, self.shop_bot_ai_fallback_model),)
            if self.shop_bot_ai_fallback_model
            else ()
        )
        return ModelRoute(ModelRef(Provider.OPENROUTER, self.shop_bot_ai_model), fallbacks)
