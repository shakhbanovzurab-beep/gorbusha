"""Connectors' tasks (plan §3.5): sweeps of due grants, keep-alive, revocation, key rotation,
and Atlassian's personal data report.

The sweeps are ticks the scheduler queues; each due grant becomes a task in its
owner's scope, which claims the grant before it works it, so a duplicate task does nothing.
A grant task is not retried by the broker: its due time is the retry — the revocation moves
it forward after a refusal, the keep-alive an hour after a failure. The report runs every six
days, inside Atlassian's seven-day cycle, as a task the broker retries while Atlassian is
unavailable; reporting twice is harmless.
"""

from datetime import timedelta
from typing import Any, Final
from uuid import UUID

from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.schedule.jobs import DueRowSource, PeriodicJob
from gorbusha.core.tasks.declaration import (
    MAX_DELIVERIES,
    NO_RETRY,
    TRANSIENT_FAILURES,
    RetryPolicy,
    TaskDeclaration,
    TaskHandler,
    TaskKind,
)
from gorbusha.core.tasks.payloads import ScopedTaskPayload
from gorbusha.core.tasks.queues import TaskQueue
from gorbusha.core.tasks.sender import TaskSender
from gorbusha.features.connectors.application.atlassian_accounts import AtlassianAccounts
from gorbusha.features.connectors.application.grant_tokens import GrantTokens
from gorbusha.features.connectors.application.key_rotation import KeyRotation
from gorbusha.features.connectors.application.lifecycle_sweeps import DueGrant, DueGrants
from gorbusha.features.connectors.application.revocation import GrantRevoker
from gorbusha.features.connectors.contracts.provider import (
    ProviderBusyError,
    ProviderUnavailableError,
)


class GrantTaskPayload(ScopedTaskPayload):
    """A task on one grant, in its owner's scope."""

    grant_id: UUID


def _tick(
    name: str, deadline: timedelta, queue: TaskQueue = TaskQueue.DEFAULT
) -> TaskDeclaration[ScopedTaskPayload]:
    return TaskDeclaration(
        name=name, queue=queue, payload=ScopedTaskPayload, deadline=deadline, retry=NO_RETRY,
        kind=TaskKind.TICK,
    )  # fmt: skip


def _work(name: str, deadline: timedelta) -> TaskDeclaration[GrantTaskPayload]:
    return TaskDeclaration(
        name=name, queue=TaskQueue.DEFAULT, payload=GrantTaskPayload, deadline=deadline,
        retry=NO_RETRY,
    )  # fmt: skip


KEEPALIVE_SWEEP: Final = _tick("connectors.keepalive_due", timedelta(minutes=1))
REVOKE_SWEEP: Final = _tick("connectors.revoke_due", timedelta(minutes=1))
ROTATE_KEYS: Final = _tick("connectors.rotate_keys", timedelta(minutes=30), TaskQueue.BULK)
KEEP_ALIVE: Final = _work("connectors.keep_alive", timedelta(minutes=1))
REVOKE_GRANT: Final = _work("connectors.revoke_grant", timedelta(minutes=2))
DUE_SOURCES: Final = (
    DueRowSource(KEEPALIVE_SWEEP, every=timedelta(minutes=5)),
    DueRowSource(REVOKE_SWEEP, every=timedelta(seconds=30)),
)
REPORT_TICK: Final = _tick("connectors.report_accounts_due", timedelta(minutes=1))
REPORT_ACCOUNTS: Final = TaskDeclaration(
    name="connectors.report_accounts", queue=TaskQueue.BULK, payload=ScopedTaskPayload,
    deadline=timedelta(minutes=15),
    retry=RetryPolicy(
        MAX_DELIVERIES, (*TRANSIENT_FAILURES, ProviderUnavailableError, ProviderBusyError)
    ),
)  # fmt: skip
PERIODIC_JOBS: Final = (
    PeriodicJob(ROTATE_KEYS, every=timedelta(days=7)),
    PeriodicJob(REPORT_TICK, every=timedelta(days=6)),
)


def grant_task(due: DueGrant) -> GrantTaskPayload:
    """The task payload of one due grant."""
    return GrantTaskPayload(user_id=due.user_id, org_id=due.org_id, grant_id=due.grant_id)


def connectors_task_handlers(
    parts: tuple[DueGrants, GrantTokens, GrantRevoker, KeyRotation, AtlassianAccounts],
    tasks: TaskSender,
) -> tuple[TaskHandler[Any], ...]:
    """The lifecycle's tasks bound to the process."""
    due, tokens, revoker, rotation, accounts = parts

    async def keepalive_due(payload: ScopedTaskPayload) -> None:
        for grant in await due.keepalive():
            await tasks.send(KEEP_ALIVE, grant_task(grant))

    async def revoke_due(payload: ScopedTaskPayload) -> None:
        for grant in await due.revocations():
            await tasks.send(REVOKE_GRANT, grant_task(grant))

    async def keep_alive(payload: GrantTaskPayload) -> None:
        await tokens.keep_alive(_scope(payload), payload.grant_id)

    async def revoke_grant(payload: GrantTaskPayload) -> None:
        await revoker.revoke_due(_scope(payload), payload.grant_id)

    async def rotate_keys(payload: ScopedTaskPayload) -> None:
        await rotation.run()

    async def report_accounts_due(payload: ScopedTaskPayload) -> None:
        await tasks.send(REPORT_ACCOUNTS, ScopedTaskPayload())

    async def report_accounts(payload: ScopedTaskPayload) -> None:
        await accounts.report()

    return (
        TaskHandler(KEEPALIVE_SWEEP, keepalive_due),
        TaskHandler(REVOKE_SWEEP, revoke_due),
        TaskHandler(KEEP_ALIVE, keep_alive),
        TaskHandler(REVOKE_GRANT, revoke_grant),
        TaskHandler(ROTATE_KEYS, rotate_keys),
        TaskHandler(REPORT_TICK, report_accounts_due),
        TaskHandler(REPORT_ACCOUNTS, report_accounts),
    )


def _scope(payload: GrantTaskPayload) -> TenancyScope:
    if payload.user_id is None:
        message = "задача гранта без человека"
        raise ValueError(message)
    return TenancyScope(payload.user_id, payload.org_id)
