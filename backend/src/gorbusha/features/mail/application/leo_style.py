"""How the account writes, learnt from its sent mail, for replies in the owner's voice.

Measured in code — sentence and message length, emoji — and described by Leo's model from up
to 40 recent sent messages, without their quoted history. The profile is rebuilt when ten new
messages were sent or after 30 days; with fewer than three sent messages there is none.
"""

import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Final
from uuid import UUID

from sqlalchemy import Select, func, select

from gorbusha.core.ai.calls import CallOrigin
from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.mail.domain.text import cut, without_quotes
from gorbusha.features.mail.infrastructure import leo_prompts as prompts
from gorbusha.features.mail.infrastructure.leo_model import MailModel, ModelCall
from gorbusha.features.mail.infrastructure.message_records import Folder, Message
from gorbusha.features.mail.infrastructure.reading_records import StyleProfile

SAMPLES: Final = 40
SAMPLE_TEXT: Final = 1_200
MIN_SAMPLES: Final = 3
REBUILD_AFTER: Final = 10
MAX_AGE: Final = timedelta(days=30)
SENTENCE: Final = re.compile(r"[.!?…]+\s")
EMOJI: Final = re.compile(r"[\U0001F300-\U0001FAFF☀-➿]")


@dataclass(frozen=True, slots=True)
class Measured:
    samples: int
    words_per_sentence: float
    words_per_message: float
    emoji_per_message: float


class LeoStyle:
    """Keeps the account's style profile."""

    def __init__(self, transactions: Transactions, model: MailModel) -> None:
        self._transactions = transactions
        self._model = model

    async def profile(self, org_id: UUID, user_id: UUID) -> dict[str, Any] | None:
        """The current profile, rebuilt first when it is missing or stale."""
        async with self._transactions.begin(TenancyScope(org_id=org_id), read_only=True) as session:
            stored = await session.get(StyleProfile, org_id)
            sent_total = int(
                await session.scalar(self._sent(org_id).with_only_columns(func.count())) or 0
            )
            fresh = stored is not None and (
                sent_total - stored.sent_total < REBUILD_AFTER
                and datetime.now(UTC) - stored.built_at < MAX_AGE
            )
            if fresh and stored is not None:
                return dict(stored.profile)
            texts = [
                cut(without_quotes(body), SAMPLE_TEXT)
                for body in await session.scalars(
                    self._sent(org_id)
                    .with_only_columns(Message.body_text)
                    .order_by(Message.sent_at.desc())
                    .limit(SAMPLES)
                )
                if body.strip()
            ]
        if len(texts) < MIN_SAMPLES:
            return None if stored is None else dict(stored.profile)
        measured = measure(texts)
        described = await self._model.ask(
            ModelCall(
                org_id=org_id,
                user_id=user_id,
                feature="mail.style",
                origin=CallOrigin.INTERACTIVE,
                system=prompts.STYLE_SYSTEM,
                user=prompts.untrusted("\n\n=====\n\n".join(texts)),
                schema_name="mail_style",
                schema=prompts.STYLE_SCHEMA,
                max_tokens=1_200,
                deadline=timedelta(seconds=60),
            )
        )
        profile = {**described, "measured": _plain(measured)}
        async with self._transactions.begin(TenancyScope(org_id=org_id)) as session:
            row = await session.get(StyleProfile, org_id)
            if row is None:
                row = StyleProfile(org_id=org_id)
                session.add(row)
            row.profile, row.samples, row.sent_total = profile, len(texts), sent_total
            row.built_at = datetime.now(UTC)
        return profile

    def _sent(self, org_id: UUID) -> Select[UUID]:
        return (
            select(Message.id)
            .join(Folder, Folder.id == Message.folder_id)
            .where(Message.org_id == org_id, Folder.role == "sent", ~Message.deleted)
        )


def measure(texts: list[str]) -> Measured:
    """Lengths and emoji of the samples, counted in code."""
    sentences = sum(max(1, len(SENTENCE.findall(text + " "))) for text in texts)
    words = sum(len(text.split()) for text in texts)
    emoji = sum(len(EMOJI.findall(text)) for text in texts)
    return Measured(
        samples=len(texts),
        words_per_sentence=round(words / max(sentences, 1), 1),
        words_per_message=round(words / max(len(texts), 1), 1),
        emoji_per_message=round(emoji / max(len(texts), 1), 2),
    )


def _plain(measured: Measured) -> dict[str, float]:
    return {
        "samples": measured.samples,
        "words_per_sentence": measured.words_per_sentence,
        "words_per_message": measured.words_per_message,
        "emoji_per_message": measured.emoji_per_message,
    }


def style_text(profile: dict[str, Any] | None) -> str:
    """The profile as the reply prompt's description of the owner's style."""
    if not profile:
        return "The owner's style is unknown: write in a clear, polite business style."
    measured = profile.get("measured", {})
    parts = [
        f"Owner's style — tone: {profile.get('tone', '')}",
        f"greetings: {'; '.join(profile.get('greetings', []))}",
        f"sign-offs: {'; '.join(profile.get('closings', []))}",
        f"typical phrases: {'; '.join(profile.get('phrases', []))}",
        f"structure: {profile.get('structure', '')}",
        f"punctuation: {profile.get('punctuation', '')}",
        f"emoji: {profile.get('emoji', '')}",
        f"by language or recipient: {profile.get('by_language', '')}",
        f"about {measured.get('words_per_sentence', '?')} words per sentence and "
        f"{measured.get('words_per_message', '?')} words per message",
    ]
    return "\n".join(parts)
