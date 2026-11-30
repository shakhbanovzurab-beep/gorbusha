"""The complaint letters, written in the caller's transaction (moderation plan)."""

from typing import Final
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.core.email.messages import EmailKind, OutgoingEmail
from gorbusha.core.email.port import EmailPort
from gorbusha.core.i18n.locales import LOCALE_BY_CODE
from gorbusha.core.ports.directory import PortDirectory
from gorbusha.features.complaints.emails.notice import KEY
from gorbusha.features.identity.contracts import ACCOUNT_PROFILE_READER

STATUS_RU: Final = {
    "reviewing": "жалоба на рассмотрении",
    "confirmed": "нарушение подтверждено",
    "rejected": "нарушение не подтверждено",
    "closed": "жалоба закрыта",
}
STATUS_EN: Final = {
    "reviewing": "the complaint is under review",
    "confirmed": "the violation is confirmed",
    "rejected": "the violation is not confirmed",
    "closed": "the complaint is closed",
}


class ComplaintNotifier:
    """Sends the person and the reported account the letters of a complaint."""

    def __init__(self, email: EmailPort, ports: PortDirectory) -> None:
        self._email = email
        self._ports = ports

    async def received(
        self, session: AsyncSession, user_id: UUID, reference: str, target: str
    ) -> None:
        russian = await self._russian(session, user_id)
        await self.notice(
            session,
            user_id,
            reference,
            "Жалоба принята" if russian else "Complaint received",
            (
                f"Мы получили жалобу {reference} на {target} и проверим её."
                if russian
                else f"We received complaint {reference} about {target} and will review it."
            ),
            (
                "Решение придёт на этот адрес. Пока жалоба рассматривается, повторно "
                "отправлять её не нужно."
                if russian
                else "The decision will arrive at this address. There is no need to file it again."
            ),
        )

    async def status_changed(
        self,
        session: AsyncSession,
        user_id: UUID,
        reference: str,
        status: str,
        resolution: str,
    ) -> None:
        russian = await self._russian(session, user_id)
        label = (STATUS_RU if russian else STATUS_EN).get(status, status)
        note = (
            resolution
            if resolution
            else (
                "Откройте раздел поддержки, если нужны подробности."
                if russian
                else "Open the support section if you need details."
            )
        )
        await self.notice(
            session,
            user_id,
            reference,
            "Решение по жалобе" if russian else "Complaint decision",
            (
                f"По жалобе {reference}: {label}."
                if russian
                else f"Complaint {reference}: {label}."
            ),
            note,
        )

    async def requested(
        self, session: AsyncSession, user_id: UUID, reference: str, body: str
    ) -> None:
        russian = await self._russian(session, user_id)
        await self.notice(
            session,
            user_id,
            reference,
            "Нужны подробности" if russian else "More details needed",
            (
                f"По жалобе {reference} нужны дополнительные сведения."
                if russian
                else f"Complaint {reference} needs more information."
            ),
            body,
        )

    async def warning(
        self, session: AsyncSession, user_id: UUID, reference: str, target: str, body: str
    ) -> None:
        russian = await self._russian(session, user_id)
        await self.notice(
            session,
            user_id,
            reference,
            "Предупреждение" if russian else "Warning",
            (
                f"На аккаунт {target} поступила жалоба {reference}; нарушение зафиксировано."
                if russian
                else f"A complaint {reference} was filed about {target}; a violation was recorded."
            ),
            body,
        )

    async def notice(  # noqa: PLR0913, PLR0917 — the letter’s four fields, explicit
        self,
        session: AsyncSession,
        user_id: UUID,
        reference: str,
        heading: str,
        lead: str,
        note: str,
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
                template=KEY,
                locale=locale,
                params={
                    "reference": reference,
                    "heading": heading,
                    "lead": lead,
                    "note": note,
                },
                user_id=user_id,
            ),
        )

    async def _russian(self, session: AsyncSession, user_id: UUID) -> bool:
        profile = await self._ports.get(ACCOUNT_PROFILE_READER).profile(session, user_id)
        return profile is not None and profile.language == "ru"
