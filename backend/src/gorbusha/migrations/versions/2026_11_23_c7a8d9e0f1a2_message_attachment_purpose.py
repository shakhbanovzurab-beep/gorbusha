"""A conversation's files use the upload purpose `message_attachment` (G4.3).

The purpose is held by files like a task's attachment: its bytes count in the sender's
storage, land at their final key and are previewed when they are an image. The holder is
`message_attachment`, so the messaging slice may claim the object through files.
"""

from alembic import op

from gorbusha.core.db.migration_scope import EVERY_HOME, MigrationScope, runs_in

revision: str = "c7a8d9e0f1a2"
down_revision: str | None = "b6f7a8c9d0e1"
branch_labels: str | None = None
depends_on: str | None = None
applies_to = EVERY_HOME

OLD_PURPOSES = (
    "'file_manager', 'recording', 'leo_attachment', 'ticket_attachment', 'workspace_upload', "
    "'app_build', 'task_attachment', 'price_list'"
)
PURPOSES = (
    "'file_manager', 'recording', 'leo_attachment', 'ticket_attachment', 'workspace_upload', "
    "'app_build', 'task_attachment', 'message_attachment', 'price_list'"
)
OLD_HOLDERS = "'task_attachment'"
HOLDERS = "'task_attachment', 'message_attachment'"


@runs_in(applies_to)
def upgrade(scope: MigrationScope) -> None:
    """Allow the new purpose and the new holder."""
    del scope
    _purpose(PURPOSES)
    _holder(HOLDERS)


@runs_in(applies_to)
def downgrade(scope: MigrationScope) -> None:
    """Remove the purpose and the holder again."""
    del scope
    _holder(OLD_HOLDERS)
    _purpose(OLD_PURPOSES)


def _purpose(values: str) -> None:
    op.drop_constraint(op.f("ck_uploads_purpose_known"), "uploads", type_="check")
    op.create_check_constraint(
        op.f("ck_uploads_purpose_known"), "uploads", f"purpose IN ({values})"
    )


def _holder(values: str) -> None:
    op.drop_constraint(op.f("ck_held_objects_holder_known"), "held_objects", type_="check")
    op.create_check_constraint(
        op.f("ck_held_objects_holder_known"), "held_objects", f"holder IN ({values})"
    )
