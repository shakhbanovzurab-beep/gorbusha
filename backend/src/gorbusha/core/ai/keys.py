"""Provider API keys: an operator's token in the EU platform table, encrypted at rest.

The token is read on demand and kept in-process for a short time, so every role picks up a
change without a restart. Without a stored token the process falls back to its environment
key; without either, the provider stays disabled.
"""

import time
from typing import Final

import structlog
from pydantic import SecretStr
from sqlalchemy import DateTime, LargeBinary, Text, delete, func
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Mapped, mapped_column

from gorbusha.core.crypto.key_ring import FernetKeyRing
from gorbusha.core.db.model_base import ModelBase, table_info
from gorbusha.core.db.transactions import HomeTransactions
from gorbusha.core.kernel.homes import Home
from gorbusha.core.kernel.tenancy import TenancyScope

OPENROUTER: Final = "openrouter"
CACHE_SECONDS: Final = 30.0
HINT_CHARACTERS: Final = 4
log = structlog.stdlib.get_logger(__name__)


class ProviderKeyRecord(ModelBase):
    """One provider's token, ciphertext only, in the EU platform home."""

    __tablename__ = "ai_provider_keys"
    __table_args__ = ({"info": table_info(homes=(Home.EU,))},)

    provider: Mapped[str] = mapped_column(Text, primary_key=True)
    ciphertext: Mapped[bytes] = mapped_column(LargeBinary)
    hint: Mapped[str] = mapped_column(Text, server_default="")
    updated_at: Mapped[object] = mapped_column(DateTime(timezone=True), server_default=func.now())


class ProviderKeyStore:
    """The provider token: the stored one, else the process's fallback, encrypted at rest."""

    def __init__(
        self,
        transactions: HomeTransactions,
        ring: FernetKeyRing | None,
        fallback: SecretStr | None = None,
    ) -> None:
        self._transactions = transactions
        self._ring = ring
        self._fallback = fallback
        self._cached: tuple[SecretStr | None, float] | None = None

    async def openrouter(self) -> SecretStr | None:
        """The token in force now; the fallback when the table is empty or unreadable."""
        cached = self._cached
        if cached is not None and time.monotonic() - cached[1] < CACHE_SECONDS:
            return cached[0]
        try:
            async with self._transactions.begin(TenancyScope(Home.EU), read_only=True) as session:
                row = await session.get(ProviderKeyRecord, OPENROUTER)
        except Exception:  # noqa: BLE001 — a missing table or DB must not disable the fallback
            log.warning("Ключ провайдера не прочитан из базы", provider=OPENROUTER)
            return self._fallback
        key = self._fallback
        if row is not None and self._ring is not None:
            try:
                key = SecretStr(self._ring.decrypt(row.ciphertext))
            except Exception:  # noqa: BLE001 — a broken row is a fallback, not a crash
                log.warning("Ключ провайдера не расшифрован", provider=OPENROUTER)
        self._cached = (key, time.monotonic())
        return key

    async def set_openrouter(self, token: str) -> SecretStr:
        """Store a checked token under the OpenRouter provider."""
        if self._ring is None:
            message = "FERNET_KEY не задан: ключ провайдера некуда сохранить"
            raise ValueError(message)
        ciphertext = self._ring.encrypt(token)
        hint = "…" + token[-HINT_CHARACTERS:] if len(token) > 2 * HINT_CHARACTERS else "…"
        async with self._transactions.begin(TenancyScope(Home.EU)) as session:
            statement = (
                insert(ProviderKeyRecord)
                .values(provider=OPENROUTER, ciphertext=ciphertext, hint=hint)
                .on_conflict_do_update(
                    index_elements=[ProviderKeyRecord.provider],
                    set_={
                        "ciphertext": ciphertext,
                        "hint": hint,
                        "updated_at": func.now(),
                    },
                )
            )
            await session.execute(statement)
        stored = SecretStr(token)
        self._cached = (stored, time.monotonic())
        return stored

    async def clear_openrouter(self) -> None:
        """Remove the stored token; the fallback applies again."""
        async with self._transactions.begin(TenancyScope(Home.EU)) as session:
            await session.execute(
                delete(ProviderKeyRecord).where(ProviderKeyRecord.provider == OPENROUTER)
            )
        self._cached = None
