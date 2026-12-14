"""What Leo reads back for a change it made itself (ADR 0098 LO-D1): English, registered.

A reversible change of a clean run takes effect at once instead of waiting for a card, so the
model reads its outcome in place of `PROPOSED`: done with the slice's own answer, refused with
the slice's typed error, or unknown — never a claim the person could not check.
"""

from typing import Final

DONE: Final = (
    "Done: Gorbusha made this change at once, since it can be undone and the person lets you "
    "make such changes yourself; they see it as done in the conversation. The result:\n{result}"
)
NOT_DONE: Final = (
    "The change was not made: Gorbusha refused it. Do not say it was done. The reason:\n{error}"
)
UNKNOWN: Final = (
    "Gorbusha could not confirm whether this change took effect. Do not say it was done; ask "
    "the person to check it before trying again."
)
AUTONOMY_TEXTS: Final = (DONE, NOT_DONE, UNKNOWN)
