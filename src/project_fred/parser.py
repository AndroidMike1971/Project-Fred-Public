"""Parser for Project Fred Universal Production Template Source Data."""

import re

from project_fred.models import Assembly, Location


LOCATION_FIELDS = {
    "customer": "customer",
    "address": "address",
    "type": "business_type",
    "form": "form",
    "date": "date",
    "time": "time",
}

ASSEMBLY_FIELDS = {
    "f/d/i": "service_type",
    "r/d": "assembly_type",
    "make": "make",
    "model": "model",
    "size": "size",
    "sn": "serial_number",
    "loc": "location",
    "ht": "height",
    "fp": "freeze_protection",
    "cv1": "cv1",
    "rv": "rv",
    "cv2": "cv2",
    "remarks": "remarks",
}


def _normalize_form(value: str) -> str:
    """Remove the template routing hint while preserving the submitted Form value."""

    value = value.strip()

    hint = "(C / CC / G)"
    if value.upper().startswith(hint):
        value = value[len(hint):].strip()

    return value


def parse_upt(text: str) -> list[Location]:
    """Parse Universal Production Template text into Location objects."""

    locations: list[Location] = []

    current_location: Location | None = None
    current_assembly: Assembly | None = None
    last_location_field: str | None = None

    for raw_line in text.splitlines():
        line = raw_line.strip()

        if not line:
            continue

        if set(line) <= {"=", "-"}:
            continue

        if re.fullmatch(r"LOCATION\s+\d+", line, flags=re.IGNORECASE):
            current_location = Location()
            locations.append(current_location)
            current_assembly = None
            last_location_field = None
            continue

        if re.fullmatch(r"#\d+", line):
            if current_location is None:
                current_location = Location()
                locations.append(current_location)

            current_assembly = Assembly()
            current_location.assemblies.append(current_assembly)
            last_location_field = None
            continue

        if ":" in line:
            label, value = line.split(":", 1)
            label = label.strip().lower()
            value = value.strip()

            if label in LOCATION_FIELDS:
                if current_location is None:
                    current_location = Location()
                    locations.append(current_location)

                attribute = LOCATION_FIELDS[label]

                if attribute == "form":
                    value = _normalize_form(value)

                setattr(current_location, attribute, value)
                last_location_field = attribute
                continue

            if label in ASSEMBLY_FIELDS:
                if current_location is None:
                    current_location = Location()
                    locations.append(current_location)

                if current_assembly is None:
                    current_assembly = Assembly()
                    current_location.assemblies.append(current_assembly)

                attribute = ASSEMBLY_FIELDS[label]
                setattr(current_assembly, attribute, value)
                last_location_field = None
                continue

        # Address commonly occupies more than one physical line.
        if current_location is not None and last_location_field == "address":
            if current_location.address:
                current_location.address += "\n" + line
            else:
                current_location.address = line

    return locations
