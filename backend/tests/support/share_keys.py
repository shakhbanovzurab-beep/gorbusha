"""Under which kind the grants of a personal row's share record are filed, by the row's kind.

A meeting's grants are filed under the meeting's own id; a file's under the id of its
knowledge item. Kinds that are absent have no share records.
"""

from collections.abc import Mapping
from typing import Final

from gorbusha.features.workspaces.infrastructure.share_records import (
    FILE_KIND,
    KNOWLEDGE_ITEM_KIND,
    MEETING_KIND,
)

SHARE_KEYS: Final[Mapping[str, str]] = {
    MEETING_KIND: MEETING_KIND,
    FILE_KIND: KNOWLEDGE_ITEM_KIND,
}
