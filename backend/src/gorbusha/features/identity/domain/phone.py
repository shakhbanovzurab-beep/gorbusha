"""A Russian mobile number as the registration stores and shows it."""

import re
from enum import StrEnum
from typing import Final

PHONE_PATTERN: Final = re.compile(r"^\+7 \(\d{3}\) \d{3}-\d{2}-\d{2}$")
NATIONAL_DIGITS: Final = 10
COUNTRY_CODE: Final = "7"


class PhoneProblem(StrEnum):
    """Why a phone number is refused; the value is the client's error code."""

    REQUIRED = "phone_required"
    INVALID = "phone_invalid"


class PhoneError(ValueError):
    """The text is not a Russian number the registration accepts."""

    def __init__(self, problem: PhoneProblem) -> None:
        self.problem = problem
        super().__init__(problem.value)


def normalize_phone(value: str) -> str:
    """A Russian number in `+7 (999) 999-99-99` form, from 10 digits, 8… or +7…."""
    digits = re.sub(r"\D", "", value.strip())
    if not digits:
        raise PhoneError(PhoneProblem.REQUIRED)
    if len(digits) == NATIONAL_DIGITS:
        national = digits
    elif len(digits) == NATIONAL_DIGITS + 1 and digits[0] in "78":
        national = digits[1:]
    else:
        raise PhoneError(PhoneProblem.INVALID)
    if len(set(national)) == 1:
        raise PhoneError(PhoneProblem.INVALID)
    return f"+7 ({national[:3]}) {national[3:6]}-{national[6:8]}-{national[8:]}"
