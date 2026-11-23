"""The acknowledgement and reply notices written in the caller's transaction (G7.2)."""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.email.messages import EmailKind, OutgoingEmail
from gorbusha.core.email.port import EmailPort
from gorbusha.core.i18n.locales import LOCALE_BY_CODE
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.identity.contracts import ACCOUNT_PROFILE_READER
from gorbusha.features.support.emails.ticket import ACKNOWLEDGED_KEY, REPLIED_KEY


class SupportNotifier:
    """Sends the person the two support letters, when their profile has an address."""

    def __init__(self, email: EmailPort, ports: PortDirectory) -> None:
        self._email = email
        self._ports = ports

    async def acknowledged(
        self, session: AsyncSession, user_id: UUID, number: int, subject: str
    ) -> None:
        await self._send(session, user_id, ACKNOWLEDGED_KEY, number, subject)

    async def replied(
        self, session: AsyncSession, user_id: UUID, number: int, subject: str
    ) -> None:
        await self._send(session, user_id, REPLIED_KEY, number, subject)

    async def _send(
        self,
        session: AsyncSession,
        user_id: UUID,
        template: str,
        number: int,
        subject: str,
    ) -> None:
        profile = await self._ports.get(ACCOUNT_PROFILE_READER).profile(session, user_id)
        if profile is None or profile.email is None:
            return
        locale = profile.language if profile.language in LOCALE_BY_CODE else "en"
        await self._email.enqueue(
            session,
            OutgoingEmail(
                recipient=profile.email,
                kind=EmailKind.NOTIFICATION,
                template=template,
                locale=locale,
                params={"number": number, "subject": subject},
                user_id=user_id,
            ),
        )
