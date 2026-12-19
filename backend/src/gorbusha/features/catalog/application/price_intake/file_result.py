"""The result of parsing one uploaded price-list file."""

from collections import Counter
from dataclasses import dataclass
from typing import Any

from gorbusha.features.catalog.domain.price_intake.models import (
    CanonicalRow,
    QuarantineEntry,
    SheetResult,
)


@dataclass(frozen=True, slots=True)
class FileResult:
    """Everything one file produced."""

    filename: str
    sheets: tuple[SheetResult, ...]
    fatal: str | None = None

    @property
    def rows(self) -> tuple[CanonicalRow, ...]:
        """Every canonical row of the file."""
        return tuple(row for sheet in self.sheets for row in sheet.rows)

    @property
    def quarantine(self) -> tuple[QuarantineEntry, ...]:
        """Every rejected row of the file."""
        return tuple(entry for sheet in self.sheets for entry in sheet.quarantine)

    def summary(self) -> dict[str, Any]:
        """Counters for logs and the operator."""
        return {
            "sheets": len(self.sheets),
            "parsed": len(self.rows),
            "quarantined": len(self.quarantine),
            "fatal": self.fatal,
            "kinds": dict(Counter(sheet.kind.value for sheet in self.sheets)),
            "quarantine_codes": dict(Counter(entry.code for entry in self.quarantine)),
            "llm_sheets": sum(1 for sheet in self.sheets if sheet.used_llm),
            "cache_hits": sum(1 for sheet in self.sheets if sheet.cache_hit),
        }
