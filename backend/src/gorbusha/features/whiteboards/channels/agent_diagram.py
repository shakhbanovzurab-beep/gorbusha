"""Excalidraw elements of a diagram the model describes as boxes and links (G8.13)."""

import secrets
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Final

from gorbusha.features.whiteboards.channels.agent_board_specs import DrawEdge, DrawNode

FONT: Final = 16
CHAR: Final = 8.5
ORIGIN_X: Final = 80.0
ORIGIN_Y: Final = 180.0
BLUE: Final = "#0369a1"
SKY: Final = "#e0f2fe"


@dataclass(frozen=True, slots=True)
class Frame:
    """Where an element stands on the board and how large it is."""

    x: float
    y: float
    width: float
    height: float


def _seed() -> int:
    return secrets.randbelow(2_000_000_000)


def _now_ms() -> int:
    return int(datetime.now(UTC).timestamp() * 1000)


def _base(kind: str, element_id: str, frame: Frame, index: int) -> dict[str, Any]:
    return {
        "id": element_id, "type": kind,
        "x": frame.x, "y": frame.y, "width": frame.width, "height": frame.height,
        "angle": 0, "strokeColor": BLUE, "backgroundColor": "transparent",
        "fillStyle": "solid", "strokeWidth": 2, "strokeStyle": "solid", "roughness": 1,
        "opacity": 100, "groupIds": [], "frameId": None, "roundness": None,
        "seed": _seed(), "version": 1, "versionNonce": _seed(), "isDeleted": False,
        "boundElements": None, "updated": _now_ms(), "link": None, "locked": False,
        "index": f"a{index}",
    }  # fmt: skip


def _text(parent: str, label: str, frame: Frame, index: int) -> dict[str, Any]:
    text = _base("text", f"{parent}-text", frame, index)
    text.update({
        "strokeColor": BLUE, "text": label, "fontSize": FONT, "fontFamily": 5,
        "textAlign": "center", "verticalAlign": "middle", "containerId": parent,
        "originalText": label, "autoResize": True, "lineHeight": 1.25,
    })  # fmt: skip
    return text


def _node_rect(
    node: DrawNode, index: int, x: float, y: float
) -> tuple[dict[str, Any], dict[str, Any]]:
    rect = _base("rectangle", f"leo-{node.id}", Frame(x, y, node.width, node.height), index)
    rect.update({"backgroundColor": SKY, "roundness": {"type": 3}, "boundElements": []})
    text_w = max(40.0, min(node.width - 12, len(node.label) * CHAR))
    text_h = FONT * 1.25
    left, top = x + (node.width - text_w) / 2, y + (node.height - text_h) / 2
    text = _text(f"leo-{node.id}", node.label, Frame(left, top, text_w, text_h), index + 1)
    return rect, text


def _arrow(
    source: dict[str, Any], target: dict[str, Any], label: str | None, index: int
) -> dict[str, Any]:
    sx, sy = source["x"], source["y"]
    sw, sh = source["width"], source["height"]
    tx, ty, th = target["x"], target["y"], target["height"]
    start_x, start_y = sx + sw, sy + sh / 2
    end_x, end_y = tx, ty + th / 2
    dx, dy = end_x - start_x, end_y - start_y
    frame = Frame(start_x, start_y, abs(dx), abs(dy))
    arrow = _base("arrow", f"leo-edge-{index}", frame, index)
    arrow.update({
        "points": [[0, 0], [dx, dy]], "lastCommittedPoint": None,
        "startBinding": {"elementId": source["id"], "focus": 0, "gap": 1},
        "endBinding": {"elementId": target["id"], "focus": 0, "gap": 1},
        "startArrowhead": None, "endArrowhead": "arrow", "elbowed": False,
    })  # fmt: skip
    if label:
        arrow["label"] = {"text": label, "fontSize": FONT}
    return arrow


def diagram_elements(nodes: list[DrawNode], edges: list[DrawEdge]) -> list[dict[str, Any]]:
    """Excalidraw elements for the diagram, appended after the board's own."""
    boxes: dict[str, dict[str, Any]] = {}
    elements: list[dict[str, Any]] = []
    index = 1000
    for position, node in enumerate(nodes):
        x = node.x if node.x is not None else ORIGIN_X + (position % 3) * 300
        y = node.y if node.y is not None else ORIGIN_Y + (position // 3) * 180
        rect, text = _node_rect(node, index, x, y)
        boxes[node.id] = rect
        elements.extend((rect, text))
        index += 2
    for position, edge in enumerate(edges):
        source, target = boxes.get(edge.source), boxes.get(edge.target)
        if source is None or target is None:
            continue
        arrow = _arrow(source, target, edge.label, index + position)
        elements.append(arrow)
        for box in (source, target):
            bound = box.get("boundElements")
            if isinstance(bound, list):
                bound.append({"type": "arrow", "id": arrow["id"]})
    return elements
