"""Settings of the price intake's model calls (`PRICE_PARSER_*`).

The model is the operator's choice on Admin > AI models (role `price_import`); these settings
only bound the work and name the models to use while that role has no default.
"""

from datetime import timedelta
from typing import Final

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_MODELS: Final = "z-ai/glm-5.3-flash,deepseek/deepseek-v4-flash"


class PriceParserSettings(BaseSettings):
    """How much model work one file may take, and whether the model is asked at all."""

    model_config = SettingsConfigDict(env_prefix="PRICE_PARSER_", extra="ignore")

    # Выключатель модели: без неё разбор детерминированный, как без ключа OpenRouter.
    llm_enabled: bool = True
    # Модели, пока у роли price_import нет умолчания; первая — основная, остальные — запасные.
    models: str = DEFAULT_MODELS
    timeout_seconds: float = Field(default=90.0, gt=0, le=300)
    max_output_tokens: int = Field(default=16_384, ge=1024, le=65_536)
    # Строк в одном запросе извлечения и запросов одного файла одновременно.
    batch_size: int = Field(default=40, ge=5, le=150)
    concurrency: int = Field(default=4, ge=1, le=16)
    # Сколько строк одного файла модель дочитывает: потолок цены файла с мусором.
    max_model_rows: int = Field(default=4000, ge=0, le=50_000)

    @property
    def model_list(self) -> tuple[str, ...]:
        """The fallback route's models, the primary first."""
        return tuple(model.strip() for model in self.models.split(",") if model.strip())

    @property
    def deadline(self) -> timedelta:
        """How long one model call may take."""
        return timedelta(seconds=self.timeout_seconds)
