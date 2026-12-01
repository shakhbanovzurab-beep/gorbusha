"""The legal-entity rules of a registration: a valid INN and an active organisation."""

from dataclasses import dataclass
from enum import StrEnum
from typing import Final

# Юрлицо — 10 цифр, индивидуальный предприниматель — 12.
INN_LENGTHS: Final = frozenset({10, 12})
INN_WEIGHTS_10: Final = (2, 4, 10, 3, 5, 9, 4, 6, 8)
INN_WEIGHTS_11: Final = (7, 2, 4, 10, 3, 5, 9, 4, 6, 8)
INN_WEIGHTS_12: Final = (3, 7, 2, 4, 10, 3, 5, 9, 4, 6, 8)
MAX_NAME: Final = 60
MAX_LEGAL_NAME: Final = 200
MAX_ADDRESS: Final = 300
MAX_CITY: Final = 120
MAX_PHONE: Final = 40
MAX_CONTACT: Final = 120


class CompanyProblem(StrEnum):
    """Why a legal entity is refused; the value is the client's error code."""

    INN_INVALID = "inn_invalid"
    NOT_FOUND = "company_not_found"
    INACTIVE = "company_inactive"
    NOT_LEGAL = "company_not_legal"
    INCOMPLETE = "company_incomplete"


@dataclass(frozen=True, slots=True)
class CompanyFacts:
    """A company as the registry returns it, clipped to the account's columns."""

    name: str
    legal_name: str
    inn: str
    kpp: str
    ogrn: str
    address: str
    city: str
    phone: str
    email: str
    contact_name: str
    status: str
    legal: bool


def normalize_inn(value: str) -> str:
    """A legal entity's 10-digit or entrepreneur's 12-digit INN with valid check digits."""
    digits = value.strip()
    if len(digits) not in INN_LENGTHS or not digits.isascii() or not digits.isdigit():
        raise InvalidInnError
    if len(digits) == 10:
        if _check_digit(digits[:9], INN_WEIGHTS_10) != int(digits[-1]):
            raise InvalidInnError
    else:
        if _check_digit(digits[:10], INN_WEIGHTS_11) != int(digits[10]):
            raise InvalidInnError
        if _check_digit(digits[:11], INN_WEIGHTS_12) != int(digits[11]):
            raise InvalidInnError
    return digits


def check_company(company: CompanyFacts) -> None:
    """Refuse a company that is not active or lacks the fields an account needs."""
    if company.status.upper() != "ACTIVE":
        raise CompanyError(CompanyProblem.INACTIVE)
    if not company.name.strip() or not company.legal_name.strip() or not company.inn:
        raise CompanyError(CompanyProblem.INCOMPLETE)


def clip(value: str, limit: int) -> str:
    """The value within a column's limit."""
    return value.strip()[:limit]


def _check_digit(digits: str, weights: tuple[int, ...]) -> int:
    total = sum(int(digit) * weight for digit, weight in zip(digits, weights, strict=True))
    return total % 11 % 10


class CompanyError(ValueError):
    """A company the registration cannot accept, with the client's error code."""

    def __init__(self, problem: CompanyProblem) -> None:
        self.problem = problem
        super().__init__(problem.value)


class InvalidInnError(ValueError):
    """The INN is not a 10- or 12-digit number with valid check digits."""
