"""The account readers the order benches bind beside the market (G2.3)."""

import uuid
from collections.abc import Collection

from gorbusha.core.kernel.homes import Home


class NoAvatars:
    """The order tests do not upload account photos."""

    async def urls(self, home: Home, org_ids: Collection[uuid.UUID]) -> dict[uuid.UUID, None]:
        del home
        return {org_id: None for org_id in org_ids}
