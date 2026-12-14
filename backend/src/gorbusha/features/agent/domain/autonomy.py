"""When Leo makes a change itself, without a card (ADR 0098 LO-D1, the owner's of 2026-12-14).

A reversible change runs at once in Leo's own turn — text or voice — while the person keeps
Settings > Leo's switch on: a status, a price, a draft, a task moved. Everything else waits for
the person's approval on a card, as before: a change that cannot be undone exactly
(compensable, irreversible: an order sent, a letter, a message, a deletion), and any change
whose card asks for care — the run read text from outside Gorbusha, or a judge asked for a
warning. A slice's port and an external agent never get it: no person is in that loop.
"""

from gorbusha.core.agent_tools.spec import Reversibility
from gorbusha.features.agent.domain.actions import ProposalOrigin
from gorbusha.features.agent.domain.friction import Friction


def runs_at_once(
    reversibility: Reversibility,
    friction: Friction,
    origin: ProposalOrigin,
    *,
    autonomy: bool,
) -> bool:
    """Whether the change takes effect without a card."""
    return (
        autonomy
        and origin is ProposalOrigin.TURN
        and reversibility is Reversibility.REVERSIBLE
        and friction is Friction.STANDARD
    )
