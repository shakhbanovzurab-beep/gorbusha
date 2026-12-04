"""Settings of the price-intake model calls and its fingerprint cache."""

from pathlib import Path
from typing import Final

from pydantic import AliasChoices, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

from gorbusha.core.ai.adapters.openrouter import OPENROUTER_API

DEFAULT_MODELS: Final = "deepseek/deepseek-v4-flash,z-ai/glm-5.3-flash,minimax/minimax-m3.1-flash"


class PriceParserSettings(BaseSettings):
    """Everything the optional LLM path needs; the key is never logged."""

    model_config = SettingsConfigDict(
        env_prefix="PRICE_PARSER_",
        extra="ignore",
        case_sensitive=False,
        populate_by_name=True,
    )

    api_key: SecretStr | None = Field(
        default=None,
        validation_alias=AliasChoices("OPENROUTER_API_KEY", "PRICE_PARSER_API_KEY"),
    )
    base_url: str = OPENROUTER_API
    models: str = DEFAULT_MODELS
    timeout_seconds: float = Field(default=60.0, gt=0, le=300)
    max_retries: int = Field(default=2, ge=0, le=5)
    max_output_tokens: int = Field(default=4096, ge=256, le=16384)
    batch_size: int = Field(default=30, ge=1, le=100)
    cache_dir: Path = Path(".cache/price_parser")
    llm_enabled: bool = True
    # Рассуждение съедало весь ответ: DeepSeek упирался в max_tokens и возвращал пустой JSON.
    reasoning_enabled: bool = False

    @property
    def model_list(self) -> tuple[str, ...]:
        """The primary model and its fallbacks, in order."""
        return tuple(model.strip() for model in self.models.split(",") if model.strip())

    @property
    def has_key(self) -> bool:
        """Whether a provider key is configured."""
        return self.api_key is not None and bool(self.api_key.get_secret_value())
