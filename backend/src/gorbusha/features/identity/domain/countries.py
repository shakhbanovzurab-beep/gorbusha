"""The country a person confirms at registration, as an ISO 3166-1 alpha-2 code."""

import re
from dataclasses import dataclass
from typing import Final

COUNTRY_CODE: Final = re.compile(r"[A-Z]{2}")


class InvalidCountryError(ValueError):
    """The value is not an ISO 3166-1 alpha-2 code."""


@dataclass(frozen=True, slots=True)
class CountryCode:
    """An ISO 3166-1 alpha-2 code in upper case."""

    value: str

    def __post_init__(self) -> None:
        if not COUNTRY_CODE.fullmatch(self.value):
            message = "код страны — две латинские буквы ISO 3166-1"
            raise InvalidCountryError(message)
