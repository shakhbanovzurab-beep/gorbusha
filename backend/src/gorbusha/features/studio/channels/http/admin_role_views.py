"""Admin > AI models: a role's default model and fallback, and Leo's temperature, as the API
shows and takes them (studio plan §3.5)."""

from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field

from gorbusha.features.studio.domain.defaults import RoleDefault
from gorbusha.features.studio.domain.roles import TEMPERATURE_MAX, TEMPERATURE_MIN, ModelRole


class AdminRoleDefault(BaseModel):
    """A role's default and fallback, and the temperature the operator set for it."""

    role: ModelRole
    model_id: str
    fallback_model_id: str | None
    temperature: float | None = Field(
        description="The sampling temperature set for the role; null is the built-in one."
    )


class AdminRoleDefaultBody(BaseModel):
    """A role's new default and optional fallback."""

    model_config = ConfigDict(extra="forbid")

    model_id: str = Field(min_length=1, max_length=64)
    fallback_model_id: str | None = Field(default=None, min_length=1, max_length=64)


class AdminRoleTemperatureBody(BaseModel):
    """The temperature of a role whose call settings are the platform's (Leo)."""

    model_config = ConfigDict(extra="forbid")

    temperature: float | None = Field(
        ge=float(TEMPERATURE_MIN),
        le=float(TEMPERATURE_MAX),
        description="0 to 2, rounded to a hundredth; null restores the built-in temperature.",
    )

    def decimal(self) -> Decimal | None:
        """The temperature as the domain takes it: its decimal text, never a binary float."""
        return None if self.temperature is None else Decimal(str(self.temperature))


def default_view(default: RoleDefault) -> AdminRoleDefault:
    """The contract's view of a role's defaults."""
    return AdminRoleDefault(
        role=default.role,
        model_id=default.model_id,
        fallback_model_id=default.fallback_id,
        temperature=None if default.temperature is None else float(default.temperature),
    )


def leo_default_of(defaults: tuple[RoleDefault, ...]) -> str | None:
    """Leo's default model, if one is set."""
    return next((item.model_id for item in defaults if item.role is ModelRole.LEO), None)
