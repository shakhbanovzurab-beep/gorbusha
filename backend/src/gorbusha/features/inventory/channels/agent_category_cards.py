"""Cards and model-facing failures for Leo's category tools (ADR 0098 package 4)."""

from gorbusha.core.agent_tools.results import PlannedEffect, Preview, ToolErrorCode
from gorbusha.core.kernel.errors import AppError
from gorbusha.features.inventory.channels.agent_category_bulk_plan import preview_delete_many
from gorbusha.features.inventory.channels.agent_category_words import (
    CATEGORY_WORDING,
    DELETE_WORDING,
)

ROOT_PARENT = "__root__"


def failure(error: AppError) -> tuple[ToolErrorCode, str | None]:
    """The model-facing code of a slice refusal and the field to correct."""
    if error.code == "store_category_not_found":
        return ToolErrorCode.NOT_FOUND, "name"
    if error.code == "store_category_parent_not_found":
        return ToolErrorCode.NOT_FOUND, "parent"
    if error.code == "store_category_exists":
        return ToolErrorCode.CONFLICT, "new_name"
    if error.code == "store_category_name_invalid":
        return ToolErrorCode.INVALID_ARGUMENTS, "name"
    if error.code == "store_category_move_into_itself":
        return ToolErrorCode.CONFLICT, "parent"
    return ToolErrorCode.FAILED, None


def preview_edit(planned: PlannedEffect) -> Preview:
    """The card of a category action with the values it changes."""
    action, name = str(planned.data["action"]), str(planned.data["name"])
    params: dict[str, str | int] = {"action": action, "name": name}
    if action == "create":
        if planned.data.get("parent") is not None:
            params["parent"] = str(planned.data["parent"])
        return Preview(CATEGORY_WORDING.key, params)
    if action == "reparent":
        params["parent"] = str(planned.data.get("parent") or ROOT_PARENT)
        return Preview(CATEGORY_WORDING.key, params)
    goods = int(str(planned.data.get("goods") or 0))
    params["goods"] = goods
    if action == "rename":
        params["new_name"] = str(planned.data["new_name"])
    elif action == "move":
        destination = str(planned.data.get("destination") or "")
        if destination:
            params["action"], params["destination"] = "move", destination
        else:
            params["action"] = "uncategorize"
    elif action == "markup":
        params["markup"] = f"{planned.data['markup_percent']}%"
    else:
        params["stock"] = int(str(planned.data["stock"]))
    return Preview(CATEGORY_WORDING.key, params)


def preview_delete(planned: PlannedEffect) -> Preview:
    """The card of a category deletion, or of the whole batch."""
    if planned.data.get("bulk"):
        return preview_delete_many(planned)
    return Preview(
        DELETE_WORDING.key,
        {"name": str(planned.data["name"]), "goods": int(str(planned.data["goods"]))},
    )
