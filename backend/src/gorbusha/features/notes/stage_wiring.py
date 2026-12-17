"""The pipeline's stage handlers this process runs, from its settings (plan steps 6, 9a, 10, 29).

The findings and write-up stages use studio's platform route of the `leo` role, the same
model installed for Leo; `NOTES_MODEL` stands in only where studio is not bound. The
recording's stages — intake, transcribe and align — need the transcription model, which
marks the speakers too (ADR 0073), and the tools — `ffprobe`, `ffmpeg` and `prlimit` — on
the path (the runtime image has them); the transcript cleanup after Scribe also takes
Leo's model through studio, with `NOTES_ENHANCE_MODEL` only as the fallback without it. A
stage without its handler waits for a process that has it, so a development machine
without a model or the tools leaves runs pending.
"""

import shutil
from typing import Final

import structlog

from gorbusha.core.ai.calls import ModelRef, ModelRoute, Provider
from gorbusha.core.features import CoreServices
from gorbusha.features.notes.application.align_stage import AlignStage
from gorbusha.features.notes.application.enhance_stage import EnhanceStage
from gorbusha.features.notes.application.findings_stage import FindingsStage
from gorbusha.features.notes.application.intake_stage import IntakeStage
from gorbusha.features.notes.application.notes_model import NotesModel
from gorbusha.features.notes.application.pipeline import StageHandler
from gorbusha.features.notes.application.stage_reads import transcript_budget
from gorbusha.features.notes.application.transcribe_stage import TranscribeStage
from gorbusha.features.notes.application.write_up_stage import WriteUpStage
from gorbusha.features.notes.domain.runs import Stage
from gorbusha.features.notes.infrastructure.media_tools import MediaLimits, MediaTools
from gorbusha.features.notes.infrastructure.notes_metrics import NotesMetrics
from gorbusha.features.notes.infrastructure.transcript_archive import TranscriptArchive
from gorbusha.features.notes.settings import NotesSettings

TOOLS: Final = ("ffprobe", "ffmpeg", "prlimit")
log = structlog.stdlib.get_logger(__name__)


def route_of(model: str, fallback: str | None) -> ModelRoute:
    """An OpenRouter model and its optional fallback."""
    return ModelRoute(
        ModelRef(Provider.OPENROUTER, model),
        fallbacks=(ModelRef(Provider.OPENROUTER, fallback),) if fallback else (),
    )


def notes_stages(
    services: CoreServices, metrics: NotesMetrics | None = None
) -> dict[Stage, StageHandler]:
    """The findings and write-up stages on Leo's model; `NOTES_MODEL` stands in without studio.

    The counter is created once for the whole pipeline: Prometheus refuses a second collector
    with the same name in one registry, and the recording stages count the same answers.
    """
    settings = services.settings.features.get(NotesSettings)
    metrics = metrics or NotesMetrics(services.registry)
    legacy = settings.notes_model
    route = route_of(legacy, settings.notes_fallback_model) if legacy else None
    model = NotesModel(services.ai, route, metrics)
    budget = transcript_budget(services.settings.ai_guards.ai_max_context_tokens)
    transactions, ports = services.transactions, services.ports
    archive = TranscriptArchive(services.objects)
    return {
        Stage.FINDINGS: FindingsStage(transactions, (ports, model, archive), budget),
        Stage.WRITE_UP: WriteUpStage(
            transactions, (ports, services.outbox, model, archive), budget
        ),
    }


def recording_stages(
    services: CoreServices, metrics: NotesMetrics | None = None
) -> dict[Stage, StageHandler]:
    """The recording's stages over the transcription model, Leo's cleanup model and the tools."""
    settings = services.settings.features.get(NotesSettings)
    missing = [tool for tool in TOOLS if shutil.which(tool) is None]
    if missing:
        log.warning("Нет инструментов медиа: записи не расшифровываются", missing=missing)
        return {}
    metrics = metrics or NotesMetrics(services.registry)
    tools = MediaTools(MediaLimits(settings.notes_media_seconds, settings.notes_media_memory_mb))
    route = (
        route_of(settings.notes_transcribe_model, settings.notes_transcribe_fallback_model)
        if settings.notes_transcribe_model
        else None
    )
    transactions, ports, objects = services.transactions, services.ports, services.objects
    return {
        Stage.INTAKE: IntakeStage(transactions, (ports, objects, tools)),
        Stage.TRANSCRIBE: TranscribeStage(
            transactions,
            (ports, objects, tools),
            (services.ai, route),
            EnhanceStage(
                transactions,
                (ports, objects),
                (
                    NotesModel(
                        services.ai,
                        route_of(
                            settings.notes_enhance_model,
                            settings.notes_enhance_fallback_model,
                        ),
                        metrics,
                    ),
                    route_of(
                        settings.notes_enhance_model,
                        settings.notes_enhance_fallback_model,
                    ),
                ),
                metrics,
            ),
        ),
        Stage.ALIGN: AlignStage(transactions, objects),
    }


def pipeline_stages(services: CoreServices) -> dict[Stage, StageHandler]:
    """Every stage handler this process runs, on one counter of the model's answers."""
    metrics = NotesMetrics(services.registry)
    return {**notes_stages(services, metrics), **recording_stages(services, metrics)}
