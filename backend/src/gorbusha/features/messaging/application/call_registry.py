"""The calls of the messenger in the database: one winner, one outcome (ADR 0112).

Every transition is a conditional change of one row under a lock, so two devices answering at
once, a hang-up racing an answer and a sweep racing both leave one state and one outcome.
"""

from datetime import UTC, datetime
from http import HTTPStatus
from uuid import UUID

from sqlalchemy import delete, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.db.transactions import Transactions
from gorbusha.core.kernel.errors import AppError
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.messaging.application.conversation_facts import find_conversation
from gorbusha.features.messaging.application.conversation_models import Actor
from gorbusha.features.messaging.domain.calls import (
    KEEP_ENDED,
    RECORD_AGAIN,
    RING_FOR,
    SILENCE,
    CallFacts,
    CallOutcome,
    CallState,
    outcome_of,
)
from gorbusha.features.messaging.infrastructure.call_records import ConversationCall

DUE_LIMIT = 100


def call_facts(row: ConversationCall) -> CallFacts:
    """The row as the services pass it on."""
    return CallFacts(
        id=row.id,
        conversation_id=row.conversation_id,
        store_org_id=row.store_org_id,
        supplier_org_id=row.supplier_org_id,
        caller_org_id=row.caller_org_id,
        caller_user_id=row.caller_user_id,
        answerer_user_id=row.answerer_user_id,
        media=row.media,
        state=CallState(row.state),
        outcome=None if row.outcome is None else CallOutcome(row.outcome),
        answered_at=row.answered_at,
        ended_at=row.ended_at,
        deadline_at=row.deadline_at,
    )


class CallRegistry:
    """Starts, answers, keeps and ends calls."""

    def __init__(self, transactions: Transactions) -> None:
        self._transactions = transactions

    async def start(
        self, actor: Actor, conversation_id: UUID, call_id: UUID, media: str
    ) -> tuple[CallFacts, tuple[CallFacts, ...]]:
        """A ringing call, and the caller's forgotten ones this closes.

        When the other side is already calling this account, `call_crossed` lets the client
        answer that call instead of ringing back at it.
        """
        async with self._transactions.begin(TenancyScope(actor.user_id, actor.org_id)) as session:
            row = await find_conversation(session, actor.org_id, conversation_id, lock=True)
            at = datetime.now(UTC)
            open_calls = await session.scalars(
                select(ConversationCall)
                .where(
                    ConversationCall.conversation_id == conversation_id,
                    ConversationCall.state != CallState.ENDED.value,
                )
                .with_for_update()
            )
            closed: list[CallFacts] = []
            for found in open_calls:
                if found.id == call_id:
                    return call_facts(found), ()
                live = found.deadline_at is not None and found.deadline_at > at
                if live and found.caller_org_id != actor.org_id:
                    ringing = found.state == CallState.RINGING.value
                    code = "call_crossed" if ringing else "call_busy"
                    raise AppError(code, HTTPStatus.CONFLICT)
                _end(found, outcome_of(CallState(found.state), by_caller=True), at)
                closed.append(call_facts(found))
            if await session.get(ConversationCall, call_id) is not None:
                raise AppError("call_over", HTTPStatus.CONFLICT)
            call = ConversationCall(
                id=call_id,
                conversation_id=conversation_id,
                store_org_id=row.store_org_id,
                supplier_org_id=row.supplier_org_id,
                caller_org_id=actor.org_id,
                caller_user_id=actor.user_id,
                media=media,
                state=CallState.RINGING.value,
                started_at=at,
                deadline_at=at + RING_FOR,
            )
            session.add(call)
            await session.flush()
            return call_facts(call), tuple(closed)

    async def answer(self, actor: Actor, call_id: UUID, device: str | None) -> CallFacts:
        """Take a ringing call; the second device to answer gets `call_taken`."""
        async with self._transactions.begin(TenancyScope(actor.user_id, actor.org_id)) as session:
            call = await _locked(session, call_id)
            at = datetime.now(UTC)
            if call is None or call.caller_org_id == actor.org_id:
                raise AppError("call_over", HTTPStatus.CONFLICT)
            if call.state == CallState.ACTIVE.value:
                if device is not None and call.answerer_device == device:
                    return call_facts(call)
                raise AppError("call_taken", HTTPStatus.CONFLICT)
            expired = call.deadline_at is None or call.deadline_at <= at
            if call.state == CallState.ENDED.value or expired:
                raise AppError("call_over", HTTPStatus.CONFLICT)
            call.state = CallState.ACTIVE.value
            call.answerer_user_id, call.answerer_device = actor.user_id, device
            call.answered_at, call.deadline_at = at, at + SILENCE
            return call_facts(call)

    async def hang_up(self, actor: Actor, call_id: UUID) -> CallFacts | None:
        """End the call for both sides; None when it is unknown or already over."""
        async with self._transactions.begin(TenancyScope(actor.user_id, actor.org_id)) as session:
            call = await _locked(session, call_id)
            if call is None or call.state == CallState.ENDED.value:
                return None
            by_caller = call.caller_org_id == actor.org_id
            _end(call, outcome_of(CallState(call.state), by_caller=by_caller), datetime.now(UTC))
            return call_facts(call)

    async def alive(self, actor: Actor, call_id: UUID) -> None:
        """A side still holds the call: push its silence deadline forward."""
        async with self._transactions.begin(TenancyScope(actor.user_id, actor.org_id)) as session:
            await session.execute(
                update(ConversationCall)
                .where(
                    ConversationCall.id == call_id,
                    ConversationCall.state == CallState.ACTIVE.value,
                )
                .values(deadline_at=datetime.now(UTC) + SILENCE)
            )

    async def ringing(self, actor: Actor) -> tuple[CallFacts, ...]:
        """The calls ringing at this account now, for a device that has just connected."""
        call = ConversationCall
        async with self._transactions.begin(
            TenancyScope(actor.user_id, actor.org_id), read_only=True
        ) as session:
            rows = await session.scalars(
                select(call)
                .where(
                    or_(
                        call.store_org_id == actor.org_id,
                        call.supplier_org_id == actor.org_id,
                    ),
                    call.caller_org_id != actor.org_id,
                    call.state == CallState.RINGING.value,
                    call.deadline_at > datetime.now(UTC),
                )
                .order_by(call.started_at)
            )
            return tuple(call_facts(row) for row in rows)

    async def recorded(self, call: CallFacts) -> None:
        """The thread has the call's service message: nothing is left to do for it."""
        async with self._transactions.begin(_caller(call)) as session:
            await session.execute(
                update(ConversationCall)
                .where(ConversationCall.id == call.id)
                .values(deadline_at=None)
            )

    async def due(self) -> tuple[CallFacts, ...]:
        """Calls whose deadline passed: unanswered, silent or without their message."""
        async with self._transactions.begin(TenancyScope(), read_only=True, sweep=True) as session:
            rows = await session.scalars(
                select(ConversationCall)
                .where(ConversationCall.deadline_at <= datetime.now(UTC))
                .order_by(ConversationCall.deadline_at)
                .limit(DUE_LIMIT)
            )
            return tuple(call_facts(row) for row in rows)

    async def expire(self, call: CallFacts) -> CallFacts | None:
        """End a due call, or claim one that still needs its message; None if another did."""
        async with self._transactions.begin(_caller(call)) as session:
            row = await _locked(session, call.id)
            at = datetime.now(UTC)
            if row is None or row.deadline_at is None or row.deadline_at > at:
                return None
            if row.state == CallState.ENDED.value:
                row.deadline_at = at + RECORD_AGAIN
            else:
                _end(row, outcome_of(CallState(row.state), by_caller=True), at)
            return call_facts(row)

    async def purge(self) -> None:
        """Forget calls that ended a month ago; the thread keeps their messages."""
        async with self._transactions.begin(TenancyScope(), sweep=True) as session:
            await session.execute(
                delete(ConversationCall).where(
                    ConversationCall.ended_at < datetime.now(UTC) - KEEP_ENDED
                )
            )


def _end(call: ConversationCall, outcome: CallOutcome, at: datetime) -> None:
    """The one place a call ends; the sweep retries its message until `recorded`."""
    ended_at = at
    active, deadline = call.state == CallState.ACTIVE.value, call.deadline_at
    if active and deadline is not None and deadline <= at:
        # Замолчавший звонок кончился, когда его подтвердили в последний раз, а не сейчас.
        ended_at = max(deadline - SILENCE, call.answered_at or at)
    call.state, call.outcome = CallState.ENDED.value, outcome.value
    call.ended_at, call.deadline_at = ended_at, at + RECORD_AGAIN


def _caller(call: CallFacts) -> TenancyScope:
    return TenancyScope(call.caller_user_id, call.caller_org_id)


async def _locked(session: AsyncSession, call_id: UUID) -> ConversationCall | None:
    return await session.scalar(
        select(ConversationCall).where(ConversationCall.id == call_id).with_for_update()
    )
