"""Transcript cleanup after Scribe takes the same platform model installed for Leo."""

import json
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import cast

from prometheus_client import CollectorRegistry

from gorbusha.core.ai.calls import ModelRef, ModelRoute, Provider
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.core.storage.port import ObjectInfo, ObjectStorage, ObjectStream
from gorbusha.features.identity.contracts import CONSENT_READER
from gorbusha.features.notes.application.enhance_stage import EnhanceStage
from gorbusha.features.notes.application.pipeline import StageWork
from gorbusha.features.notes.domain.runs import RunSource, Stage
from gorbusha.features.notes.infrastructure.notes_metrics import NotesMetrics
from gorbusha.features.studio.contracts import (
    MODEL_ROUTES,
    ModelCapability,
    ModelRole,
    ModelRoleUnconfiguredError,
    ResolvedRoute,
)
from tests.core.ai.bench import set_prices
from tests.features.notes.notes_bench import NOTES_MODEL, Consents, NotesBench


@dataclass
class LeoStudio:
    """Studio's platform route of Leo, and no notes role."""

    leo_route: ModelRoute
    roles: list[ModelRole] = field(default_factory=list)

    async def platform_route(self, role: ModelRole) -> ModelRoute:
        self.roles.append(role)
        if role is not ModelRole.LEO:
            raise ModelRoleUnconfiguredError(role)
        return self.leo_route

    async def route(
        self,
        session: object,
        who: object,
        role: ModelRole,
        chosen: str | None = None,
        needs: frozenset[ModelCapability] = frozenset(),
    ) -> ResolvedRoute:
        del session, who, role, chosen, needs
        raise AssertionError("cleanup must use Leo's model")


class MemoryStream:
    """An object stream over the test's bytes."""

    def __init__(self, key: str, body: bytes) -> None:
        self.info = ObjectInfo(
            key=key,
            size=len(body),
            etag="",
            last_modified=datetime.now(UTC),
            content_type="application/json",
        )
        self._body = body

    async def chunks(self, size: int) -> AsyncIterator[bytes]:
        del size
        yield self._body


@dataclass
class MemoryStorage:
    """The bucket's read/write surface over a dict."""

    objects: dict[str, bytes] = field(default_factory=dict)

    async def put(self, key: str, body: bytes, *, content_type: str) -> ObjectInfo:
        self.objects[key] = body
        return ObjectInfo(
            key=key,
            size=len(body),
            etag="",
            last_modified=datetime.now(UTC),
            content_type=content_type,
        )

    @asynccontextmanager
    async def open(self, key: str) -> AsyncIterator[ObjectStream]:
        yield MemoryStream(key, self.objects[key])


async def test_transcript_cleanup_uses_leo_s_model(notes_bench: NotesBench) -> None:
    meeting = await notes_bench.meeting([])
    leo_ref = ModelRef(Provider.OPENROUTER, "probe/leo")
    await set_prices(
        notes_bench.db.transactions, leo_ref, input_token="0.000001", output_token="0.000004"
    )
    studio = LeoStudio(ModelRoute(leo_ref))
    ports = PortDirectory()
    ports.install(
        [CONSENT_READER.bind(Consents(everyone=True)), MODEL_ROUTES.bind(studio)]
    )  # fmt: skip
    storage = MemoryStorage()
    key = "transient/transcript/run.json"
    raw = {"channelized": True, "parts": [{"segments": [{"speaker": 0, "text": "helo world"}]}]}
    storage.objects[key] = json.dumps(raw).encode()
    notes_bench.model.answer("enhance", '{"lines": [{"index": 0, "text": "Hello, world."}]}')
    stage = EnhanceStage(
        notes_bench.db.transactions,
        (ports, cast("ObjectStorage", storage)),
        (notes_bench.notes_model, ModelRoute(NOTES_MODEL)),
        NotesMetrics(CollectorRegistry()),
    )
    work = StageWork(
        meeting.scope, meeting.run_id, meeting.meeting_id, RunSource.IMPORT, Stage.TRANSCRIBE, 1
    )

    await stage.enhance(work, key)

    assert studio.roles == [ModelRole.LEO]
    [asked] = notes_bench.model.of("enhance")
    assert asked.model == "probe/leo"
    saved = json.loads(storage.objects[key])
    assert saved["parts"][0]["segments"][0]["text"] == "Hello, world."
