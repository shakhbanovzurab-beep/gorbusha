"""The uploaded profile photo of a person, as a short-lived public link."""

from collections.abc import Collection, Mapping
from typing import Final, Protocol
from uuid import UUID

from gorbusha.core.kernel.homes import Home
from gorbusha.core.ports.keys import PortKey


class AvatarUrlReader(Protocol):
    """The uploaded profile photo of a person, as a short-lived public link."""

    async def avatar_urls(
        self, home: Home, user_ids: Collection[UUID]
    ) -> Mapping[UUID, str | None]:
        """A link to each person's avatar, or None when they have none."""
        ...


AVATAR_URLS: Final = PortKey[AvatarUrlReader]("identity.avatar_urls")
