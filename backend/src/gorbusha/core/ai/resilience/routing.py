"""A call along its route: each model admitted, guarded and tried in turn (§3.5).

For each model of the `ModelRoute`, in order: admission (its provider's client, consent,
prices), its breaker, a slot of its provider, then the call with one retry before the first
byte. A provider failure — or an open breaker, a full provider, a missing client or price —
moves the call to the next model; a refusal of the input or of consent stops it at once.
Only when the route is exhausted does the caller see the last failure. The deadline of the
context covers the whole route.

A stream is retried and moved on only before its first piece: once a piece reached the
caller, a failure ends the stream. A model that stays silent past the operation's patience
gives way to the next one; the last model of the route is waited for as long as a stream is.
"""

import asyncio
from collections.abc import AsyncGenerator, AsyncIterator, Awaitable, Callable
from contextlib import AsyncExitStack, aclosing, asynccontextmanager
from typing import Final

from gorbusha.core.ai.admission import Admission
from gorbusha.core.ai.calls import CallContext, ModelRef, ModelRoute
from gorbusha.core.ai.errors import AiCallError, AiFailure
from gorbusha.core.ai.recording import CallRecorder
from gorbusha.core.ai.resilience.breakers import Gate
from gorbusha.core.ai.resilience.operations import (
    Attempt,
    Metered,
    Operation,
    Resilience,
    StreamOperation,
    as_standard,
    deadline_of,
    replay,
    standard_of,
)
from gorbusha.core.ai.results import ChatDelta, PaidCallError
from gorbusha.core.ai.spend.guard import SpendGuard
from gorbusha.core.ai.telemetry import INTERRUPTED, OK, CallTelemetry, CallWatch

# Сбои провайдера: их считает выключатель модели.
PROVIDER_FAILURES: Final = frozenset(
    {AiFailure.PROVIDER_ERROR, AiFailure.RATE_LIMITED, AiFailure.DEADLINE_EXCEEDED}
)
# С этими отказами вызов уходит к следующей модели маршрута.
NEXT_MODEL: Final = PROVIDER_FAILURES | {
    AiFailure.MODEL_UNAVAILABLE,
    AiFailure.MODEL_UNPRICED,
    AiFailure.RETRY_LATER,
}


class RouteRunner:
    """Runs calls along their routes and records what each answered call cost."""

    def __init__(
        self,
        admission: Admission,
        recorder: CallRecorder,
        resilience: Resilience,
        spend: SpendGuard,
        telemetry: CallTelemetry,
    ) -> None:
        self._admission = admission
        self._recorder = recorder
        self._guards = resilience
        self._spend = spend
        self._telemetry = telemetry

    @property
    def admission(self) -> Admission:
        """The admission of calls, for the port's live sessions."""
        return self._admission

    @property
    def guards(self) -> Resilience:
        """Breakers and slots, for the port's live sessions."""
        return self._guards

    @property
    def spend(self) -> SpendGuard:
        """Spend control, for the port's turns and live sessions."""
        return self._spend

    async def call[C, R: Metered](
        self, context: CallContext, route: ModelRoute, operation: Operation[C, R]
    ) -> R:
        """The answer of the first model of the route that gives one."""
        last: AiCallError | None = None
        async for attempt in self._attempts(context, route, operation.kind, operation.client_of):
            if isinstance(attempt, AiCallError):
                last = attempt
                continue
            hold = await self._spend.reserve(attempt.call, operation.estimate)
            watch = self._telemetry.start(attempt.call)
            try:
                result = await self._sent(attempt, context, operation.send)
            except PaidCallError as paid:
                watch.end(paid.failure.value)
                await self._recorder.record_failed(attempt.call, paid.usage, attempt.index)
                last = await self._failed(attempt.call.model, AiCallError(paid.failure))
                continue
            except AiCallError as error:
                watch.end(error.failure.value)
                last = await self._failed(attempt.call.model, error)
                continue
            else:
                watch.end(OK)
                await self._answered(attempt, operation.kind)
                await self._recorder.record(attempt.call, result.usage, later=operation.cost_later)
                await self._spend.consume(context, result.usage, attempt.call)
                return result
            finally:
                watch.end(INTERRUPTED)
                await self._spend.release(hold)
        raise last or AiCallError(AiFailure.MODEL_UNAVAILABLE)

    async def stream[C](
        self,
        context: CallContext,
        route: ModelRoute,
        operation: StreamOperation[C],
    ) -> AsyncGenerator[ChatDelta]:
        """The pieces of the first model that starts answering; usage recorded once."""
        last: AiCallError | None = None
        async for attempt in self._attempts(context, route, "chat", operation.client_of):
            if isinstance(attempt, AiCallError):
                last = attempt
                continue
            hold = await self._spend.reserve(attempt.call, operation.estimate)
            watch = self._telemetry.start(attempt.call)
            more = attempt.index + 1 < len(route.models)
            try:
                async with self._started(attempt, context, operation, more=more) as opened:
                    if isinstance(opened, AiCallError):
                        watch.end(opened.failure.value)
                        last = await self._failed(attempt.call.model, opened)
                        continue
                    watch.first_piece()
                    await self._answered(attempt, "chat")
                    async with aclosing(self._recorded(attempt, opened, watch)) as pieces:
                        async for delta in pieces:
                            yield delta
                    return
            finally:
                watch.end(INTERRUPTED)
                await self._spend.release(hold)
        raise last or AiCallError(AiFailure.MODEL_UNAVAILABLE)

    async def answer[C, R: Metered](
        self, context: CallContext, route: ModelRoute, operation: Operation[C, R]
    ) -> R:
        """The call within the context's deadline; the route's standard model answers an
        expensive call the kill switch paused."""
        try:
            async with deadline_of(context):
                try:
                    return await self.call(context, route, operation)
                except AiCallError as paused:
                    standard = standard_of(route, paused)
                    if standard is None:
                        raise
                return await self.call(as_standard(context), standard, operation)
        except TimeoutError:
            raise AiCallError(AiFailure.DEADLINE_EXCEEDED) from None

    async def answer_stream[C](
        self, context: CallContext, route: ModelRoute, operation: StreamOperation[C]
    ) -> AsyncGenerator[ChatDelta]:
        """The stream within the deadline; the standard model takes a paused expensive one."""
        started = False
        try:
            async with deadline_of(context):
                try:
                    async with aclosing(self.stream(context, route, operation)) as pieces:
                        async for delta in pieces:
                            started = True
                            yield delta
                except AiCallError as paused:
                    standard = standard_of(route, paused)
                    if started or standard is None:
                        raise
                    fallback = self.stream(as_standard(context), standard, operation)
                    async with aclosing(fallback) as pieces:
                        async for delta in pieces:
                            yield delta
        except TimeoutError:
            raise AiCallError(AiFailure.DEADLINE_EXCEEDED) from None

    async def _attempts[C](
        self,
        context: CallContext,
        route: ModelRoute,
        kind: str,
        client_of: Callable[[ModelRef], C],
    ) -> AsyncIterator[Attempt[C] | AiCallError]:
        """Each model of the route: tried, or why it is skipped; a refusal of consent stops all."""
        for index, model in enumerate(route.models):
            try:
                client = client_of(model)
                call = await self._admission.admit(context, ModelRoute(model), kind)
            except AiCallError as refused:
                if refused.failure not in NEXT_MODEL:
                    raise
                yield refused
                continue
            gate = await self._guards.breakers.allow(model)
            if gate is Gate.OPEN:
                yield AiCallError(AiFailure.MODEL_UNAVAILABLE)
                continue
            yield Attempt(index, client, call, gate)

    async def _sent[C, R](
        self, attempt: Attempt[C], context: CallContext, send: Callable[[C, ModelRef], Awaitable[R]]
    ) -> R:
        """The call within a slot of its provider, retried once before the first byte."""
        model = attempt.call.model
        async with self._guards.slots.held(model.provider, context.call_class, session=False):
            return await self._guards.retries.attempt(
                model.provider, lambda: send(attempt.client, model)
            )

    @asynccontextmanager
    async def _started[C](
        self,
        attempt: Attempt[C],
        context: CallContext,
        operation: StreamOperation[C],
        *,
        more: bool,
    ) -> AsyncIterator[AsyncGenerator[ChatDelta] | AiCallError]:
        """A stream whose first piece arrived, holding its slot; or the failure before it: with
        `more` models to try, silence past the operation's patience is one, never retried.

        Only the slot and the first piece are guarded here: a failure of a started stream
        reaches the caller through the stream itself.
        """
        model = attempt.call.model
        patience = operation.patience.total_seconds() if more and operation.patience else None

        async def first_piece() -> AsyncGenerator[ChatDelta]:
            pieces = operation.open(attempt.client, model)
            try:
                async with asyncio.timeout(patience):
                    first = await anext(pieces)
            except StopAsyncIteration:
                return replay(None, None)
            except TimeoutError:
                raise AiCallError(AiFailure.DEADLINE_EXCEEDED) from None
            return replay(first, pieces)

        async with AsyncExitStack() as held:
            try:
                await held.enter_async_context(
                    self._guards.slots.held(model.provider, context.call_class, session=False)
                )
                stream = await self._guards.retries.attempt(model.provider, first_piece)
            except AiCallError as refused:
                yield refused
                return
            yield stream

    async def _recorded[C](
        self, attempt: Attempt[C], pieces: AsyncGenerator[ChatDelta], watch: CallWatch
    ) -> AsyncGenerator[ChatDelta]:
        """The pieces of a started stream; the usage of its last piece is recorded once."""
        recorded = False
        try:
            async with aclosing(pieces):
                async for delta in pieces:
                    if delta.usage is not None and not recorded:
                        await self._recorder.record(attempt.call, delta.usage)
                        usage = delta.usage
                        await self._spend.consume(attempt.call.context, usage, attempt.call)
                        recorded = True
                    yield delta
        except AiCallError as broken:
            watch.end(broken.failure.value)
            if broken.failure in PROVIDER_FAILURES:
                await self._guards.breakers.failed(attempt.call.model)
            raise
        else:
            watch.end(OK)
        finally:
            if not recorded:
                # Провайдер берёт деньги и за оборванный поток, а расход без usage не узнать.
                await self._recorder.lost(attempt.call)

    async def _failed(self, model: ModelRef, error: AiCallError) -> AiCallError:
        """Count a provider failure on the model's breaker; stop on any other refusal."""
        if error.failure in PROVIDER_FAILURES:
            await self._guards.breakers.failed(model)
        if error.failure not in NEXT_MODEL:
            raise error
        return error

    async def _answered[C](self, attempt: Attempt[C], kind: str) -> None:
        await self._guards.breakers.succeeded(attempt.call.model, attempt.gate)
        if attempt.index:
            self._guards.metrics.fell_back(attempt.call.model.provider.value, kind)
