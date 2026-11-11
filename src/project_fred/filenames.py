"""Completed-report filename generation for Project Fred."""

from collections import Counter
from datetime import datetime

from project_fred.models import Location


SERVICE_CODES = {
    "D": "DOM",
    "F": "FIRE",
    "I": "IRR",
}


class FilenameError(ValueError):
    """Raised when an adopted report filename cannot be determined safely."""


def _service_code(service_type: str) -> str:
    """Convert technician F/D/I routing to the adopted filename code."""

    value = service_type.strip().upper()

    try:
        return SERVICE_CODES[value]
    except KeyError as exc:
        raise FilenameError(
            f"Unsupported or uncertain service type: {service_type!r}."
        ) from exc


def _compact_date(date_value: str) -> str:
    """Convert supported inspection-date text to compact MDDYY-style form."""

    value = date_value.strip()

    for date_format in ("%m/%d/%Y", "%m/%d/%y"):
        try:
            parsed = datetime.strptime(value, date_format)
            return f"{parsed.month}{parsed.day:02d}{parsed.year % 100:02d}"
        except ValueError:
            continue

    raise FilenameError(
        f"Inspection date cannot be converted safely: {date_value!r}."
    )


def build_report_filenames(location: Location) -> list[str]:
    """Return one adopted report filename per assembly in a location."""

    customer = location.customer.strip()

    if not customer:
        raise FilenameError("Customer is required for report filename generation.")

    compact_date = _compact_date(location.date)

    service_codes = [
        _service_code(assembly.service_type)
        for assembly in location.assemblies
    ]

    totals = Counter(service_codes)
    sequence = Counter()

    filenames: list[str] = []

    for service_code in service_codes:
        sequence[service_code] += 1

        parts = [customer, service_code]

        if totals[service_code] > 1:
            parts.append(str(sequence[service_code]))

        parts.append(compact_date)

        filenames.append(" ".join(parts) + ".pdf")

    return filenames
