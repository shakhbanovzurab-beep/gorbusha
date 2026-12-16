"""Leo's category cards carry the exact action, category and goods count."""

from decimal import Decimal

from gorbusha.core.agent_tools.previews import render_preview
from gorbusha.core.agent_tools.results import PlannedEffect
from gorbusha.features.inventory.application.categories import StoreCategories
from gorbusha.features.inventory.channels.agent_category_specs import CategoryArgs, DeleteCategory
from gorbusha.features.inventory.channels.agent_category_words import (
    CATEGORY_WORDING,
    DELETE_WORDING,
)
from gorbusha.features.inventory.domain.products import ManualDraft
from tests.features.inventory.test_agent_tools import Tools, context
from tests.features.inventory.test_products import products, seed
from tests.harness.database_access import DatabaseAccess


async def test_category_action_previews_render_in_the_person_s_language(
    db: DatabaseAccess,
) -> None:
    store, user, _ = await seed(db)
    await products(db).create_manual(
        store,
        ManualDraft(
            sku="M-1",
            name="Phone",
            category="Смартфоны",
            purchase_price=Decimal("1000"),
            stock=2,
        ),
    )
    await StoreCategories(db.transactions).create(store, "Аксессуары")
    tools, call = Tools(db), context(user, store)
    edit = tools.write("inventory.edit_category")
    cases = [
        (CategoryArgs(action="create", name="Телефоны"), "create"),
        (CategoryArgs(action="create", name="Планшеты", parent="Смартфоны"), "create"),
        (CategoryArgs(action="rename", name="Смартфоны", new_name="Телефоны"), "rename"),
        (CategoryArgs(action="reparent", name="Смартфоны", parent="Аксессуары"), "reparent"),
        (CategoryArgs(action="reparent", name="Смартфоны", parent=""), "reparent"),
        (CategoryArgs(action="move", name="Смартфоны", destination="Аксессуары"), "move"),
        (CategoryArgs(action="move", name="Смартфоны", destination=""), "uncategorize"),
        (CategoryArgs(action="markup", name="Смартфоны", markup_percent=Decimal("15")), "markup"),
        (CategoryArgs(action="stock", name="Смартфоны", stock=7), "stock"),
    ]
    for arguments, action in cases:
        planned = await edit.plan(arguments, call)
        assert isinstance(planned, PlannedEffect)
        preview = await edit.preview(planned, call)
        assert preview.key == CATEGORY_WORDING.key
        assert preview.params["action"] == action
        rendered = render_preview(CATEGORY_WORDING, preview, "ru")
        assert rendered.title.strip()
        assert all(label.strip() and value.strip() for label, value in rendered.fields)

    delete = tools.write("inventory.delete_category")
    planned = await delete.plan(DeleteCategory(name="Смартфоны"), call)
    assert isinstance(planned, PlannedEffect)
    preview = await delete.preview(planned, call)
    assert preview.key == DELETE_WORDING.key
    assert preview.params == {"name": "Смартфоны", "goods": 1}
    assert render_preview(DELETE_WORDING, preview, "en").title == (
        "Delete the category “Смартфоны”"
    )
