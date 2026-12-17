"""`gorbusha agent failures`: Leo's problematic runs for an engineer's failure review.

    gorbusha agent failures list [--days N] [--limit N]   metadata only, no text
    gorbusha agent failures show RUN_ID                   one run's trace, audited

The list reads `agent_runs` under the sweep role and prints one JSON object per problematic
run: failed or unanswered outcomes, many rounds or calls, long duration and repeated tools.
The show command reads the run's messages with its tool rounds and digests in the person's
transaction, records `leo_thread_read` in the admin's audit log, and prints the whole trace as
JSON. This is the diagnostic entry point of the self-improvement loop: a reviewed blocker
becomes a regression test or an evaluation scenario.
"""

import json
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final, Literal, TextIO
from uuid import UUID

import structlog

from gorbusha.composition.features import FEATURES
from gorbusha.composition.platform import open_platform
from gorbusha.composition.startup import load_process_settings
from gorbusha.composition.telemetry import open_telemetry
from gorbusha.core.config.roles import ProcessRole
from gorbusha.features.agent.application.failure_reads import FailureReads

EXIT_OK: Final = 0
EXIT_FAILED: Final = 1
log = structlog.stdlib.get_logger(__name__)


@dataclass(frozen=True, slots=True)
class AgentFailuresCommand:
    """What the engineer asked for."""

    action: Literal["list", "show"]
    run_id: UUID | None
    days: int
    limit: int


async def run_agent_failures(
    environ: Mapping[str, str], command: AgentFailuresCommand, out: TextIO = sys.stdout
) -> int:
    """List problematic runs or show one trace; return the exit code."""
    role = ProcessRole.AGENT
    settings = load_process_settings(environ, role, FEATURES)
    if settings is None:
        return EXIT_FAILED
    async with (
        open_telemetry(settings, role) as telemetry,
        open_platform(settings, role, telemetry, FEATURES) as platform,
    ):
        reads = FailureReads(platform.services.transactions, platform.services.ports)
        if command.action == "list":
            for run in await reads.newest(command.days, command.limit):
                out.write(json.dumps(run.listed(), ensure_ascii=False) + "\n")
            return EXIT_OK
        run_id = command.run_id
        trace = None if run_id is None else await reads.show(run_id)
        if trace is None:
            log.error("Неудачного хода нет", run=str(run_id))
            return EXIT_FAILED
        out.write(json.dumps(trace, ensure_ascii=False, indent=2) + "\n")
        return EXIT_OK


__all__ = ["AgentFailuresCommand", "run_agent_failures"]
