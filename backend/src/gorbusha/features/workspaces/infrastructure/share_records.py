"""The kinds a member's own resource and its grants are filed under in a workspace's records.

A personal meeting's record is a `workspace_meeting_shares` row, a personal file's a
`workspace_knowledge_items` row of source `personal`; `resource_grants` files a meeting's
grants under the meeting and a file's under its knowledge item. Reading follows the account
policy and never these records: they are written off when a member leaves or a file moves.
"""

from typing import Final

MEETING_KIND: Final = "meeting"
FILE_KIND: Final = "file"
KNOWLEDGE_ITEM_KIND: Final = "knowledge_item"
