"""Triage without the model: only signals that do not depend on a language (CLAUDE.md).

Used when Leo's model cannot read a message (no consent, no model, no tokens, the day's cap).
The verdict is conservative: it never invents a task or a deadline, and its reason is a code
the cabinet translates.
"""

from dataclasses import dataclass
from enum import StrEnum


class Addressed(StrEnum):
    """How the mailbox is named on the message."""

    TO = "to"
    CC = "cc"
    HIDDEN = "hidden"


@dataclass(frozen=True, slots=True)
class Signals:
    bulk: bool
    addressed: Addressed
    owner_replied_before: int
    dismissed_before: int
    confirmed_before: int
    answered: bool
    outgoing: bool


@dataclass(frozen=True, slots=True)
class RuleVerdict:
    triage: str
    urgency: str
    reason_code: str


def triage_by_rules(signals: Signals) -> RuleVerdict:
    """The verdict of the signals alone: the first rule that applies, in order."""
    rules = (
        (signals.outgoing, RuleVerdict("fyi", "low", "rule_outgoing")),
        (signals.bulk, RuleVerdict("low", "low", "rule_bulk")),
        (
            signals.dismissed_before > signals.confirmed_before,
            RuleVerdict("fyi", "low", "rule_sender_dismissed"),
        ),
        (signals.addressed is not Addressed.TO, RuleVerdict("fyi", "low", "rule_copied")),
        (signals.answered, RuleVerdict("fyi", "low", "rule_answered")),
        (
            signals.owner_replied_before > 0 or signals.confirmed_before > 0,
            RuleVerdict("needs_you", "medium", "rule_known_correspondent"),
        ),
    )
    return next(
        (verdict for applies, verdict in rules if applies), RuleVerdict("fyi", "low", "rule_direct")
    )
