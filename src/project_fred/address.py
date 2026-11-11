"""Address handling for Project Fred report adapters."""

from dataclasses import dataclass
import re


class AddressParseError(ValueError):
    """Raised when a submitted address cannot be safely separated."""


@dataclass(frozen=True)
class AddressParts:
    street: str
    city: str
    state: str
    postal_code: str


CITY_STATE_ZIP = re.compile(
    r"^(?P<city>.+?),\s*"
    r"(?P<state>[A-Za-z]{2})\s+"
    r"(?P<postal>\d{5}(?:-\d{4})?)$"
)


def parse_address(value: str) -> AddressParts:
    """
    Separate a Project Fred multiline mailing address.

    Expected structure:

        street/address line
        CITY, ST ZIP

    Multiple street/address lines are preserved by joining them with
    a single space. Submitted text is otherwise preserved rather than
    silently normalized.
    """

    lines = [
        line.strip()
        for line in value.splitlines()
        if line.strip()
    ]

    if len(lines) < 2:
        raise AddressParseError(
            f"Address must contain a street line and city/state/ZIP: {value!r}"
        )

    locality = lines[-1]
    match = CITY_STATE_ZIP.fullmatch(locality)

    if not match:
        raise AddressParseError(
            f"Unable to parse city/state/ZIP from address: {locality!r}"
        )

    street = " ".join(lines[:-1])

    return AddressParts(
        street=street,
        city=match.group("city"),
        state=match.group("state"),
        postal_code=match.group("postal"),
    )
