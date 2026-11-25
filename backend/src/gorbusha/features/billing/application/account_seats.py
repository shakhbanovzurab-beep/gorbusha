"""Seats for a Gorbusha account before company billing arrives (G8.11).

The owner creates the account and its team is invited by people, not bought per seat;
the plan catalogue already carries the account's limits. This binding answers the
workspaces' seat port without pretending a company subscription exists, so onboarding
and invitations work while the per-seat ledger is still a later package.
"""

from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from gorbusha.features.workspaces.contracts import ACCOUNT_TEAM_LIMIT, PaidSeats, SeatAllowance

ACCOUNT_SEATS = ACCOUNT_TEAM_LIMIT


class AccountSeats(SeatAllowance):
    """Every account has room for its owner and team; no trial end is charged."""

    async def seats(self, session: AsyncSession, org_id: UUID) -> PaidSeats:
        del session, org_id
        return PaidSeats(ACCOUNT_SEATS, None)

    async def start_trial(self, session: AsyncSession, org_id: UUID, seats: int) -> PaidSeats:
        del session, org_id, seats
        return PaidSeats(ACCOUNT_SEATS, None)
