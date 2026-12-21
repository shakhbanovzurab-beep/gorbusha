"""The state of a store's price-list import while it runs and a day after (Valkey).

The job is ephemeral: the products it writes are the source of truth, the job only tells
the cabinet how far the import got and what it skipped.
"""

import json
from dataclasses import dataclass
from datetime import timedelta
from typing import Any, Final, Literal
from uuid import UUID

from redis.asyncio import Redis

from gorbusha.core.kv.keys import build_key
from gorbusha.features.inventory.domain.imports import RowProblem

TTL: Final = timedelta(days=1)
type JobStatus = Literal["processing", "done", "failed"]


@dataclass(frozen=True, slots=True)
class ImportJob:
    """How far an import got; counts and problems once it is done, a code once it failed."""

    id: UUID
    status: JobStatus
    created: int = 0
    updated: int = 0
    skipped: int = 0
    problems: tuple[RowProblem, ...] = ()
    error: str | None = None
    removed: int = 0


class ImportJobs:
    """Reads and writes an account's import jobs."""

    def __init__(self, valkey: Redis) -> None:
        self._valkey = valkey

    async def put(self, org_id: UUID, job: ImportJob) -> None:
        """Save the job's state for a day."""
        body = json.dumps(_payload(job), ensure_ascii=False)
        await self._valkey.set(_key(org_id, job.id), body, ex=int(TTL.total_seconds()))

    async def get(self, org_id: UUID, job_id: UUID) -> ImportJob | None:
        """The job of this account, or None when it is unknown or expired."""
        raw = await self._valkey.get(_key(org_id, job_id))
        if raw is None:
            return None
        data: dict[str, Any] = json.loads(raw)
        return ImportJob(
            id=job_id,
            status=data["status"],
            created=int(data.get("created", 0)),
            updated=int(data.get("updated", 0)),
            skipped=int(data.get("skipped", 0)),
            problems=tuple(RowProblem(*item) for item in data.get("problems", [])),
            error=data.get("error"),
            removed=int(data.get("removed", 0)),
        )


def _key(org_id: UUID, job_id: UUID) -> str:
    return build_key("inventory", "price-import", str(org_id), str(job_id))


def _payload(job: ImportJob) -> dict[str, Any]:
    return {
        "status": job.status,
        "created": job.created,
        "updated": job.updated,
        "skipped": job.skipped,
        "problems": [[item.sheet, item.row, item.code] for item in job.problems],
        "error": job.error,
        "removed": job.removed,
    }
