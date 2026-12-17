"""What studio gives a meeting's notes and the transcript cleanup (notes step 25).

The model is studio's platform route of the `leo` role — the model installed for Leo on
Admin > AI models, with its fallback — so findings, the write-up and the transcript cleanup
after Scribe always use Leo's model. The operator's `meeting_summary` addendum, the person's
own words about themselves when they send them to notes (ST-D2 as amended by the owner on
2026-10-29), and the person's `notes` prompt, as a style block, go into the findings' and the
write-up's instructions before the answer's format, which notes keep and place last.
Colleagues read the notes, so the words only steer what matters to the person and are never
quoted. `NOTES_MODEL` stands in only where studio is not bound; without Leo's default a run
fails `model_role_unconfigured`.
"""

from dataclasses import dataclass
from typing import Final

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.ai.calls import CallClass, ModelRoute
from gorbusha.core.kernel.tenancy import TenancyScope
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.notes.application.pipeline import StageFailedError
from gorbusha.features.notes.infrastructure.prompts import (
    CONTEXT_BLOCK,
    CONTRACT_START,
    GUIDANCE_BLOCK,
    STYLE_BLOCK,
)
from gorbusha.features.studio.contracts import (
    MODEL_ROUTES,
    PROMPT_RESOLVER,
    ModelRole,
    ModelRoleUnconfiguredError,
    PlatformFeature,
    PromptRole,
)

MODEL_ROLE_UNCONFIGURED: Final = "model_role_unconfigured"


@dataclass(frozen=True, slots=True)
class NotesStudio:
    """Studio's route of the run — none is `NOTES_MODEL` — and the two blocks of its prompts."""

    route: ModelRoute | None = None
    call_class: CallClass = CallClass.STANDARD
    guidance: str = ""
    style: str = ""
    context: str = ""

    def styled(self, instructions: str) -> str:
        """The instructions with studio's blocks before the answer's format."""
        blocks = [
            *([GUIDANCE_BLOCK.format(text=self.guidance)] if self.guidance else []),
            *([CONTEXT_BLOCK.format(text=self.context)] if self.context else []),
            *([STYLE_BLOCK.format(text=self.style)] if self.style else []),
        ]
        if not blocks:
            return instructions
        head, marker, contract = instructions.partition(CONTRACT_START)
        return "\n\n".join([head, *blocks]) + marker + contract


async def leo_model_route(
    ports: PortDirectory, fallback: ModelRoute | None = None
) -> ModelRoute | None:
    """Leo's platform route, the same model notes and transcript cleanup use."""
    routes = ports.all(MODEL_ROUTES)
    if not routes:
        return fallback
    try:
        return await routes[0].platform_route(ModelRole.LEO)
    except ModelRoleUnconfiguredError as error:
        raise StageFailedError(MODEL_ROLE_UNCONFIGURED) from error


async def notes_studio(
    ports: PortDirectory, session: AsyncSession, scope: TenancyScope
) -> NotesStudio:
    """Studio's part of the run, read in its transaction; empty without studio or a person."""
    resolvers, routes = ports.all(PROMPT_RESOLVER), ports.all(MODEL_ROUTES)
    user_id = scope.user_id
    if user_id is None or not resolvers or not routes:
        return NotesStudio()
    route = await leo_model_route(ports)
    resolver = resolvers[0]
    guidance = await resolver.feature_prompt(PlatformFeature.MEETING_SUMMARY)
    style = (await resolver.role_prompt(session, user_id, PromptRole.NOTES)).body or ""
    context = await resolver.personal_context(session, user_id, PromptRole.NOTES)
    return NotesStudio(route, CallClass.STANDARD, guidance, style, context)
