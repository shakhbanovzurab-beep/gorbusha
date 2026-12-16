"""Stable fingerprints of a run's tool calls, used to refuse uncontrolled repeats."""

import hashlib
import json
from collections.abc import Mapping

from gorbusha.features.agent.domain.determinism import canonical


def _tool_name(name: str) -> str:
    """The dotted tool name, whichever spelling the wire used."""
    if "." not in name and "__" in name:
        return name.replace("__", ".")
    return name


def _arguments(value: Mapping[str, object] | str) -> object:
    if isinstance(value, str):
        try:
            return json.loads(value)
        except ValueError:
            return value
    return dict(value)


def call_fingerprint(name: str, arguments: Mapping[str, object] | str) -> str:
    """The digest of one call's tool and exact arguments: the same call has the same key."""
    payload = canonical({"tool": _tool_name(name), "arguments": _arguments(arguments)})
    return hashlib.sha256(payload.encode()).hexdigest()
