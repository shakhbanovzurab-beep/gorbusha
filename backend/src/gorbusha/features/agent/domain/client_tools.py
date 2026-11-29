"""Client-side tools that change the cabinet, not the data (Leo §8.2).

The agent's turn emits their arguments as a `client.action`; the page that owns the state
applies them. They live in the toolsets of the pages they serve, so a text turn gets them
from that page and a voice session gets them with every other tool.
"""

from typing import Final

DASHBOARD: Final = "analytics.dashboard"
SQL: Final = "catalog.sql"
