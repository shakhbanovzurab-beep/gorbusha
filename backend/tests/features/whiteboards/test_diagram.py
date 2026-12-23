"""The elements Leo's whiteboard write appends (agent G8.13)."""

from gorbusha.features.whiteboards.channels.agent_board_specs import DrawEdge, DrawNode
from gorbusha.features.whiteboards.channels.agent_diagram import diagram_elements


def test_two_boxes_and_an_arrow_bind_to_each_other() -> None:
    nodes = [
        DrawNode(id="api", label="API", x=0, y=0),
        DrawNode(id="db", label="Database", x=300, y=0),
    ]
    elements = diagram_elements(nodes, [DrawEdge(source="api", target="db")])

    boxes = [item for item in elements if item["type"] == "rectangle"]
    texts = [item for item in elements if item["type"] == "text"]
    arrows = [item for item in elements if item["type"] == "arrow"]

    assert [box["id"] for box in boxes] == ["leo-api", "leo-db"]
    assert [text["containerId"] for text in texts] == ["leo-api", "leo-db"]
    assert [text["text"] for text in texts] == ["API", "Database"]
    assert len(arrows) == 1
    assert arrows[0]["startBinding"]["elementId"] == "leo-api"
    assert arrows[0]["endBinding"]["elementId"] == "leo-db"
    assert {"type": "arrow", "id": arrows[0]["id"]} in boxes[0]["boundElements"]


def test_missing_coordinates_lay_the_boxes_out_in_a_grid() -> None:
    elements = diagram_elements(
        [DrawNode(id=str(index), label=str(index)) for index in range(4)], []
    )

    boxes = [item for item in elements if item["type"] == "rectangle"]
    assert [(box["x"], box["y"]) for box in boxes] == [
        (80, 180),
        (380, 180),
        (680, 180),
        (80, 360),
    ]
