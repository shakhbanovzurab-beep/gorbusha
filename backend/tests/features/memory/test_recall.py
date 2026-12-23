"""Recall and the profile core: the nearest current facts within the budget, their trust, and
nothing — counted — when there is nothing to give (memory step 4, MM-D6, MM-D7)."""

import uuid
from datetime import UTC, datetime, timedelta

from gorbusha.core.agent_tools.context import Taint
from gorbusha.core.agent_tools.provenance import Provenance
from gorbusha.core.ai.errors import AiFailure
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.features.identity.contracts import Principal
from gorbusha.features.memory.application.switch import MemorySwitch
from gorbusha.features.memory.infrastructure.presence import has_memories_key
from tests.features.memory.recall_bench import MODEL, RecallBench, axis


async def test_the_nearest_current_facts_come_with_their_label_and_taint(
    recall_bench: RecallBench,
) -> None:
    person, org = uuid.uuid4(), uuid.uuid4()
    recall_bench.model.known["Where do I live?"] = axis(1)
    near: dict[str, object] = {"embedding": axis(1, 0.1), "embedding_model": MODEL}
    await recall_bench.add(
        person,
        [
            {"statement": "Lives in Berlin"} | near,
            {"statement": "Mara leads design", "source_kind": "meeting", "confirmed": False,
             "source_taint": "external"} | near,
            {"statement": "Guessed", "confirmed": False} | near,
            {"statement": "Unrelated", "embedding": axis(0, 1), "embedding_model": MODEL},
            {"statement": "Waits", "status": "candidate"} | near,
            {"statement": "Old model", "embedding": axis(1), "embedding_model": "other/model"},
            {"statement": "Workspace's", "org_id": org} | near,
        ],
    )  # fmt: skip

    facts = await recall_bench.recall.recall(recall_bench.ask(person, "Where do I live?"))
    recall_bench.spaces.of[person] = {org}
    member = await recall_bench.recall.recall(recall_bench.ask(person, "Where do I live?"))

    found = {fact.statement: (fact.label, fact.taint) for fact in facts}
    assert found == {
        "Lives in Berlin": (Provenance.MEMORY, Taint.NONE),
        "Mara leads design": (Provenance.MEETING_SPEECH, Taint.EXTERNAL),
        "Guessed": (Provenance.MEMORY, Taint.EXTERNAL),
    }
    assert "Workspace's" in {fact.statement for fact in member}
    context, texts, later = recall_bench.model.calls[0]
    assert texts == ("task: search result | query: Where do I live?",)
    assert later
    assert context.scope == TenancyScope(person)


async def test_nothing_without_consent_with_memory_off_or_when_nothing_is_held(
    recall_bench: RecallBench,
) -> None:
    person, empty, off = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    await recall_bench.add(
        person, [{"statement": "Held", "embedding": axis(1), "embedding_model": MODEL}]
    )
    await recall_bench.add(
        off, [{"statement": "Held", "embedding": axis(1), "embedding_model": MODEL}]
    )
    await MemorySwitch(recall_bench.db.transactions).turn(Principal(off, 0), enabled=False)

    refused = await recall_bench.recall.recall(recall_bench.ask(person, "q", consent=False))
    calls_before = len(recall_bench.model.calls)
    nothing = await recall_bench.recall.recall(recall_bench.ask(empty, "q"))
    again = await recall_bench.recall.recall(recall_bench.ask(empty, "q"))
    switched_off = await recall_bench.recall.recall(recall_bench.ask(off, "q"))

    assert refused == nothing == again == switched_off == ()
    # Ни пустая, ни выключенная память не платит за вектор и не ждёт его.
    assert len(recall_bench.model.calls) == calls_before == 0
    assert await recall_bench.valkey.get(has_memories_key(empty)) == b"0"


async def test_a_small_memory_is_given_whole_without_asking_the_provider(
    recall_bench: RecallBench,
) -> None:
    person, org = uuid.uuid4(), uuid.uuid4()
    # Ни у одного факта ещё нет вектора, а поставщик не ответил бы в срок.
    recall_bench.model.delay = timedelta(seconds=5)
    await recall_bench.add(
        person,
        [
            {"statement": "Opens a second shop in March"},
            {"statement": "Ended", "valid_to": datetime(2026, 1, 1, tzinfo=UTC)},
            {"statement": "Another workspace's", "org_id": org},
            # Их уже показывает профиль: второй раз ход их не получает.
            {"statement": "Prefers short answers", "kind": "preference"},
            {"statement": "Pinned", "pinned": True},
        ],
    )

    facts = await recall_bench.recall.recall(recall_bench.ask(person, "What are my plans?"))

    assert [fact.statement for fact in facts] == ["Opens a second shop in March"]
    assert recall_bench.model.calls == []


async def test_an_unconfirmed_fact_reaches_a_turn_only_when_it_is_about_the_question(
    recall_bench: RecallBench,
) -> None:
    person = uuid.uuid4()
    recall_bench.model.known["Revenue?"] = axis(0, 1)
    far: dict[str, object] = {"embedding": axis(1), "embedding_model": MODEL}
    await recall_bench.add(person, [{"statement": "Heard in a meeting", "confirmed": False} | far])

    assert await recall_bench.recall.recall(recall_bench.ask(person, "Revenue?")) == ()
    assert len(recall_bench.model.calls) == 1


async def test_a_late_or_failed_call_gives_the_turn_nothing(recall_bench: RecallBench) -> None:
    person = uuid.uuid4()
    known: dict[str, object] = {"embedding": axis(1), "embedding_model": MODEL}
    await recall_bench.add(person, [{"statement": f"Held {n}"} | known for n in range(13)])

    recall_bench.model.delay = timedelta(seconds=1)
    late = await recall_bench.recall.recall(recall_bench.ask(person, "q"))
    recall_bench.model.delay, recall_bench.model.failure = timedelta(0), AiFailure.PROVIDER_ERROR
    failed = await recall_bench.recall.recall(recall_bench.ask(person, "q"))

    assert late == failed == ()


async def test_the_profile_core_is_pinned_facts_then_preferences_or_memory_off(
    recall_bench: RecallBench,
) -> None:
    person = uuid.uuid4()
    await recall_bench.add(
        person,
        [
            {"statement": "Pinned goal", "kind": "goal", "pinned": True},
            {"statement": "Prefers short answers", "kind": "preference"},
            {"statement": "Plain fact"},
            {"statement": "Waiting preference", "kind": "preference", "status": "candidate"},
        ],
    )
    scope = TenancyScope(person)

    async with recall_bench.db.transactions.begin(scope, read_only=True) as session:
        core = await recall_bench.recall.profile(session, person, 400)
    await MemorySwitch(recall_bench.db.transactions).turn(Principal(person, 0), enabled=False)
    async with recall_bench.db.transactions.begin(scope, read_only=True) as session:
        off = await recall_bench.recall.profile(session, person, 400)

    assert core.enabled
    assert sorted(fact.statement for fact in core.facts) == ["Pinned goal", "Prefers short answers"]
    assert (off.enabled, off.facts) == (False, ())
