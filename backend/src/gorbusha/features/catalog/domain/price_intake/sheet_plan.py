"""The unified layout plan a model returns for any uploaded price-list sheet."""

from typing import Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from gorbusha.features.catalog.domain.price_intake.enums import SheetKind
from gorbusha.features.catalog.domain.price_intake.headers import (
    KNOWN_FIELDS,
    ColumnPlan,
    PriceColumn,
)


class SheetPlan(BaseModel):
    """How one sheet is transformed into canonical product and offer rows."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    layout: SheetKind = SheetKind.TABLE
    header_row: int | None = Field(default=None, ge=0, le=500)
    columns: dict[str, int] = Field(default_factory=dict)
    price_columns: tuple[PriceColumn, ...] = ()
    name_from_above: bool = False
    sheet_brand: str | None = Field(default=None, max_length=120)
    sheet_category: str | None = Field(default=None, max_length=120)
    default_currency: str = Field(default="RUB", pattern=r"^[A-Z]{3}$")

    @field_validator("columns")
    @classmethod
    def _known_columns(cls, value: dict[str, int]) -> dict[str, int]:
        unknown = set(value) - KNOWN_FIELDS
        if unknown:
            raise ValueError(f"unknown fields: {sorted(unknown)}")
        if any(index < 0 or index > 500 for index in value.values()):
            raise ValueError("column indexes must be between 0 and 500")
        return value

    @model_validator(mode="after")
    def _layout_shape(self) -> Self:
        if self.layout is SheetKind.TABLE and (
            self.header_row is None or "name" not in self.columns
        ):
            raise ValueError("a table plan needs a header row and a name column")
        if self.layout is SheetKind.BLOCKS:
            if not self.name_from_above and "name" not in self.columns:
                raise ValueError("a block plan needs a name column or names above")
            fields = set(self.columns) - {"name"}
            if not self.price_columns and not fields:
                raise ValueError("a block plan needs offer columns")
        return self

    def is_valid_for(self, width: int) -> bool:
        """Whether every referenced column exists in the sheet."""
        if self.layout is SheetKind.TEXT:
            return True
        indexes = [*self.columns.values(), *(price.column for price in self.price_columns)]
        return bool(indexes) and all(0 <= index < width for index in indexes)

    def to_column_plan(self) -> ColumnPlan | None:
        """The table parser's plan, or None for another layout."""
        if self.layout is not SheetKind.TABLE or self.header_row is None:
            return None
        return ColumnPlan(
            header_row=self.header_row,
            columns=self.columns,
            price_columns=self.price_columns,
            sheet_brand=self.sheet_brand,
            sheet_category=self.sheet_category,
            default_currency=self.default_currency,
        )

    @classmethod
    def from_column_plan(cls, plan: ColumnPlan) -> Self:
        """The unified plan of the deterministic table heuristic."""
        return cls(
            layout=SheetKind.TABLE,
            header_row=plan.header_row,
            columns=plan.columns,
            price_columns=plan.price_columns,
            sheet_brand=plan.sheet_brand,
            sheet_category=plan.sheet_category,
            default_currency=plan.default_currency,
        )
