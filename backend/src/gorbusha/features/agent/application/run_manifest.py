"""The reproducibility record of one run: versions, model, generation and fingerprints.

It is written once its context and tools are known, after the memory recall and before the
first model round. The record is pure data: hashes of the system prompt, the whole message
list and the offered tool schemas, plus the routing, memory terms and model parameters. The
run's end adds the tool order and the answer's hash.
"""

import hashlib

import structlog
from pydantic import JsonValue

from gorbusha.core.ai.calls import ModelRoute
from gorbusha.core.ai.requests import ChatRequest, ImagePart, Role, TextPart
from gorbusha.features.agent.application.run_work import RunWork
from gorbusha.features.agent.application.tool_offer import TurnOffer
from gorbusha.features.agent.application.turn_task import TurnPayload
from gorbusha.features.agent.domain import determinism as controlled

log = structlog.stdlib.get_logger(__name__)


def record_manifest(
    work: RunWork,
    payload: TurnPayload,
    route: ModelRoute | None,
    request: ChatRequest,
    offer: TurnOffer,
) -> None:
    """Fix the run's conditions; same inputs and state give the same record."""
    terms = {} if payload.determinism is None else payload.determinism.model_dump(mode="json")
    controlled_mode = bool(terms.get("controlled", True))
    work.determinism = controlled.manifest(
        terms,
        prompt_sha256=controlled.text_digest(_prompt(request)),
        context_sha256=request_digest(request),
        tools_sha256=controlled.tool_fingerprint(offer.schemas()),
        routing=offer.routing(),
        memory=_memory(work),
        request=_generation(request),
    ) | {
        "model": _model(route, payload),
        "judges": {
            "router": "rule" if controlled_mode else "bound",
            "effort": "rule" if controlled_mode else "bound",
        },
    }
    log.info(
        "Leo: условия детерминированного хода",
        policy=work.determinism.get("policy"),
        seed=request.seed,
        temperature=request.temperature,
        provider_order=request.provider_order,
        prompt_sha256=work.determinism.get("prompt_sha256"),
        tools_sha256=work.determinism.get("tools_sha256"),
        routing=work.determinism.get("routing"),
    )


def _prompt(request: ChatRequest) -> str:
    system = request.messages[0] if request.messages else None
    if system is None or system.role is not Role.SYSTEM:
        return ""
    return "".join(part.text for part in system.parts if isinstance(part, TextPart))


def _memory(work: RunWork) -> dict[str, JsonValue]:
    memory = work.determinism.get("memory")
    if isinstance(memory, dict):
        return memory
    return {"on": None, "recalled": False}


def _generation(request: ChatRequest) -> dict[str, object]:
    return {
        "temperature": request.temperature,
        "max_tokens": request.max_output_tokens,
        "seed": request.seed,
        "reasoning": None if request.reasoning is None else request.reasoning.value,
        "provider_order": list(request.provider_order),
    }


def _model(route: ModelRoute | None, payload: TurnPayload) -> dict[str, object]:
    return {
        "primary": None if route is None else route.primary.model,
        "fallbacks": [] if route is None else [item.model for item in route.fallbacks],
        "standard": None if route is None or route.standard is None else route.standard.model,
        "requested_temperature": (
            None if payload.route is None else payload.route.requested_temperature
        ),
    }


def request_digest(request: ChatRequest) -> str:
    """A stable digest of the messages, text, image bytes and tool calls."""
    rows = [
        {
            "role": message.role.value,
            "text": "".join(part.text for part in message.parts if isinstance(part, TextPart)),
            "images": [
                hashlib.sha256(part.data).hexdigest()
                for part in message.parts
                if isinstance(part, ImagePart)
            ],
            "calls": [
                {"id": call.call_id, "name": call.name, "arguments": call.arguments}
                for call in message.tool_calls
            ],
            "tool_call_id": message.tool_call_id,
        }
        for message in request.messages
    ]
    return controlled.digest(rows)
