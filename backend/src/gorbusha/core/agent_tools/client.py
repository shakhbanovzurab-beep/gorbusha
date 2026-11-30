"""Names of client-side actions a page applies to its own state (Leo §8.2).

The agent emits an action's arguments as `client.action`; the page that owns the state
applies it. The names are shared by the slices that declare their tools and by the agent
that routes the action, so they live in core rather than in one slice's domain.
"""

from typing import Final

DASHBOARD: Final = "analytics.dashboard"
SQL: Final = "catalog.sql"
