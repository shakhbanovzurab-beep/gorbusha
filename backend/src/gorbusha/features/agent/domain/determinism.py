"""Controlled Determinism: the terms that make Leo's turn reproducible (Leo §5.2, AG-D15).

Leo stays autonomous — the model plans and chooses tools — but the conditions of that choice
are fixed and recorded: the policy, prompt and tool versions, the model route, temperature and
seed, the workflow's transitions, and a stable fingerprint of the context. Same inputs, state,
configuration and external conditions produce the same conditions; the model still decides
what to do inside them.

The module is deliberately pure: no clients, no clock, no database. It is the one place the
version strings and the canonical digest live, so a test can compare two turns without a
provider.
"""

import hashlib
import json
from collections.abc import Mapping, Sequence
from typing import Any, Final

from gorbusha.features.agent.domain.budgets import CALLS_PER_ROUND, HARD_ROUNDS

POLICY_VERSION: Final = "controlled-determinism@1"
WORKFLOW_VERSION: Final = "leo-turn-workflow@1"
TOOLS_VERSION: Final = "tool-registry@1"
DEFAULT_MAX_TOKENS: Final = 4_096
TEMPERATURE: Final = 0.0
SEED_BITS: Final = 31
SEED_MAX: Final = (1 << SEED_BITS) - 1
# The frame the model moves through; it is a loop, not a fixed script of one answer.
WORKFLOW: Final[Mapping[str, object]] = {
    "version": WORKFLOW_VERSION,
    "stages": ("context", "model", "tools", "approval", "end"),
    "transitions": {
        "context": ("model",),
        "model": ("tools", "end"),
        "tools": ("model", "approval"),
        "approval": ("model",),
    },
    "max_rounds": HARD_ROUNDS,
    "max_calls_per_round": CALLS_PER_ROUND,
    "completion": ("answer", "paused_on_card", "round_limit", "deadline", "stopped", "failed"),
}
RETRY_POLICY: Final[Mapping[str, object]] = {
    "model": "one retry before the first byte; then the next model of the route",
    "decision": "late, unsure or failed answers keep the rule",
    "tool": "typed refusals are answers; unexpected failures are not retried by the run",
    "action": "once per action item key",
    "task": "no queue retry; a lost worker's run is swept as process_lost",
}
API_VERSIONS: Final[Mapping[str, str]] = {
    "chat": "openrouter.chat-completions.v1",
    "decisions": "openrouter.decisions.alpha",
    "tools": "gorbusha.agent-tools.v1",
}
EXCLUDED_RANDOMNESS: Final = (
    "per-run wrapper boundary (security entropy; it labels untrusted text and never changes "
    "the model's instructions)",
    "wall-clock minute in the volatile context segment",
    "provider-side sampling after temperature and seed",
)


def plain(value: object) -> object:
    """A value as canonical JSON: mappings sorted, sequences ordered, other values as strings."""
    if isinstance(value, Mapping):
        return {str(key): plain(item) for key, item in sorted(value.items())}
    if isinstance(value, (list, tuple)):
        return [plain(item) for item in value]
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def canonical(value: object) -> str:
    """The value's one JSON spelling: no key-order or spacing variation."""
    return json.dumps(plain(value), ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def digest(value: object) -> str:
    """The SHA-256 of the value's canonical spelling."""
    return hashlib.sha256(canonical(value).encode()).hexdigest()


def text_digest(text: str) -> str:
    """The SHA-256 of a text, for prompts and answers."""
    return hashlib.sha256(text.encode()).hexdigest()


def seed_of(*parts: object) -> int:
    """A stable 31-bit seed from the turn's inputs, inside providers' signed 32-bit range."""
    return int.from_bytes(hashlib.sha256(canonical(parts).encode()).digest()[:8], "big") & SEED_MAX


def tool_fingerprint(schemas: Sequence[object]) -> str:
    """The digest of the offered tools' names, descriptions and argument schemas."""
    return digest(
        [
            {
                "name": str(getattr(schema, "name", "")),
                "description": str(getattr(schema, "description", "")),
                "parameters": getattr(schema, "parameters", {}),
            }
            for schema in schemas
        ]
    )


def manifest(  # noqa: PLR0913 — one named field per part of the record
    terms: Mapping[str, Any],
    *,
    prompt_sha256: str,
    context_sha256: str,
    tools_sha256: str,
    routing: Mapping[str, object],
    memory: Mapping[str, object],
    request: Mapping[str, object],
) -> dict[str, Any]:
    """The run's reproducibility record: versions, route, generation and fingerprints."""
    return {
        "policy": terms.get("policy", POLICY_VERSION),
        "workflow": WORKFLOW_VERSION,
        "workflow_spec": WORKFLOW,
        "prompt_version": terms.get("prompt_version"),
        "prompt_sha256": prompt_sha256,
        "tools_version": terms.get("tools_version", TOOLS_VERSION),
        "tools_sha256": tools_sha256,
        "context_sha256": context_sha256,
        "generation": request,
        "routing": dict(routing),
        "memory": dict(memory),
        "retry": RETRY_POLICY,
        "api": API_VERSIONS,
        "excluded_randomness": EXCLUDED_RANDOMNESS,
    }
