"""Batch validation for Project Fred production Source Data."""

from dataclasses import dataclass, field

from project_fred.models import Location
from project_fred.validation import validate_assembly_for_form


@dataclass
class ValidationIssue:
    """One clearly identified production blocker."""

    location_number: int
    assembly_number: int | None
    field: str
    message: str

    def __str__(self) -> str:
        prefix = f"Location {self.location_number}"

        if self.assembly_number is not None:
            prefix += f", Assembly #{self.assembly_number}"

        return f"{prefix}, {self.field}: {self.message}"


@dataclass
class BatchValidation:
    """Validation result for a complete submitted inspection template."""

    issues: list[ValidationIssue] = field(default_factory=list)

    @property
    def ready(self) -> bool:
        """True only when no production blockers were found."""
        return not self.issues


LOCATION_REQUIRED_FIELDS = {
    "customer": "Customer",
    "address": "Address",
    "business_type": "Type",
    "form": "Form",
}


ASSEMBLY_REQUIRED_FIELDS = {
    "service_type": "F/D/I",
    "assembly_type": "R/D",
    "make": "Make",
    "model": "Model",
    "size": "Size",
    "serial_number": "SN",
    "location": "Loc",
    "height": "Ht",
    "freeze_protection": "FP",
}


def validate_batch(locations: list[Location]) -> BatchValidation:
    """Validate all locations and assemblies and collect every known blocker."""

    result = BatchValidation()

    if not locations:
        result.issues.append(
            ValidationIssue(
                location_number=0,
                assembly_number=None,
                field="Source Data",
                message="No locations were found.",
            )
        )
        return result

    for location_number, location in enumerate(locations, start=1):

        for attribute, label in LOCATION_REQUIRED_FIELDS.items():
            value = getattr(location, attribute)

            if not value.strip():
                result.issues.append(
                    ValidationIssue(
                        location_number=location_number,
                        assembly_number=None,
                        field=label,
                        message="Required value is missing.",
                    )
                )

        if location.form.strip().upper() not in {"C", "CC", "G"}:
            result.issues.append(
                ValidationIssue(
                    location_number=location_number,
                    assembly_number=None,
                    field="Form",
                    message=(
                        f"Unsupported or uncertain UPT routing value: "
                        f"{location.form!r}."
                    ),
                )
            )

        if not location.assemblies:
            result.issues.append(
                ValidationIssue(
                    location_number=location_number,
                    assembly_number=None,
                    field="Assemblies",
                    message="No assemblies were found for this location.",
                )
            )
            continue

        for assembly_number, assembly in enumerate(
            location.assemblies,
            start=1,
        ):
            for attribute, label in ASSEMBLY_REQUIRED_FIELDS.items():
                value = getattr(assembly, attribute)

                if not value.strip():
                    result.issues.append(
                        ValidationIssue(
                            location_number=location_number,
                            assembly_number=assembly_number,
                            field=label,
                            message="Required value is missing.",
                        )
                    )

            assembly_validation = validate_assembly_for_form(
                assembly,
                location.form,
            )

            for blocker in assembly_validation.blockers:
                result.issues.append(
                    ValidationIssue(
                        location_number=location_number,
                        assembly_number=assembly_number,
                        field="Validation",
                        message=blocker,
                    )
                )

    return result
