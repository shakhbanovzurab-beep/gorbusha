"""The account readers the order benches bind beside the market (G2.3)."""

import uuid
from collections.abc import Collection


class NoAvatars:
    """The order tests do not upload account photos."""

    async def urls(self, org_ids: Collection[uuid.UUID]) -> dict[uuid.UUID, None]:
        return {org_id: None for org_id in org_ids}
