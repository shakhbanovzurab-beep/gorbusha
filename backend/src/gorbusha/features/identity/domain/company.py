"""The legal-entity rules of a registration: a valid INN and an active organisation."""

from dataclasses import dataclass
from enum import StrEnum
from typing import Final

INN_LENGTH: Final = 10
INN_WEIGHTS: Final = (2, 4, 10, 3, 5, 9, 4, 6, 8)
MAX_NAME: Final = 60
MAX_LEGAL_NAME: Final = 200
MAX_ADDRESS: Final = 300
MAX_CITY: Final = 120
MAX_PHONE: Final = 40
MAX_CONTACT: Final = 120


class CompanyError(ValueError):
    """A company the registration cannot accept, with the client's error code."""

    def __init__(self, problem: CompanyProblem) -> None:
        self.problem = problem
        super().__init__(problem.value)


class CompanyProblem(StrEnum):
    """Why a legal entity is refused; the value is the client's error code."""

    INN_INVALID = "inn_invalid"
    NOT_FOUND = "company_not_found"
    INACTIVE = "company_inactive"
    NOT_LEGAL = "company_not_legal"
    INCOMPLETE = "company_incomplete"


@dataclass(frozen=True, slots=True)
class CompanyFacts:
    """A legal entity as the registry returns it, clipped to the account's columns."""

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
    """A ten-digit legal-entity INN with a valid checksum."""
    digits = value.strip()
    if len(digits) != INN_LENGTH or not digits.isascii() or not digits.isdigit():
        raise InvalidInnError
    checksum = sum(
        int(digit) * weight
        for digit, weight in zip(digits[: INN_LENGTH - 1], INN_WEIGHTS, strict=True)
    )
    if checksum % 11 % 10 != int(digits[-1]):
        raise InvalidInnError
    return digits


def check_company(company: CompanyFacts) -> None:
    """Refuse a company that is not an active legal entity with the fields an account needs."""
    if not company.legal:
        raise CompanyError(CompanyProblem.NOT_LEGAL)
    if company.status.upper() != "ACTIVE":
        raise CompanyError(CompanyProblem.INACTIVE)
    if not company.name.strip() or not company.legal_name.strip() or not company.inn:
        raise CompanyError(CompanyProblem.INCOMPLETE)


def clip(value: str, limit: int) -> str:
    """The value within a column's limit."""
    return value.strip()[:limit]


class InvalidInnError(ValueError):
    """The INN is not a ten-digit legal-entity INN with a valid checksum."""
