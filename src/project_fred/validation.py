"""Performance validation for Project Fred backflow assemblies."""

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
import re

from project_fred.models import Assembly


RPZA_BRANCH_NOT_APPLICABLE = "NOT_APPLICABLE"
RPZA_BRANCH_REASON_CV1_FAILED = "CV1_FAILED"
CAW_RPZA_CV1_FAIL_REMARK = "ASSEMBLY FAILED: CV1 BELOW MINIMUM"


def zero_floor_decimal(reading: Decimal) -> Decimal:
    """Return the effective value of a finite differential-pressure reading."""
    if not reading.is_finite():
        raise ValueError("Differential-pressure reading is not finite.")
    if reading.is_signed() and reading <= 0:
        return Decimal("0")
    return reading


def zero_floor_text(source: str, reading: Decimal) -> str:
    """Preserve ordinary display text, but print negative and signed zero as 0."""
    return "0" if reading.is_zero() and source.strip().startswith("-") else source


@dataclass
class AssemblyValidation:
    """Validation result for one assembly."""

    result: str | None = None
    blockers: list[str] = field(default_factory=list)
    buffer: Decimal | None = None
    rpza_branch_state: str | None = None
    rpza_branch_reason: str | None = None

    @property
    def ready(self) -> bool:
        """True when production may continue for this validation slice."""
        return self.result in {"PASS", "FAIL"} and not self.blockers


def _reading(value: str, field_name: str, blockers: list[str]) -> Decimal | None:
    """Convert one submitted reading to Decimal without changing Source Data."""

    value = value.strip()

    if not value:
        blockers.append(f"{field_name} reading is missing.")
        return None

    try:
        reading = Decimal(value)
    except InvalidOperation:
        blockers.append(f"{field_name} reading is not numeric: {value!r}.")
        return None

    if not reading.is_finite():
        blockers.append(f"{field_name} reading is not finite: {value!r}.")
        return None

    return zero_floor_decimal(reading)


def validate_assembly(assembly: Assembly) -> AssemblyValidation:
    """Validate DC or RPZA performance readings."""

    validation = AssemblyValidation()
    assembly_type = assembly.assembly_type.strip().upper()

    if assembly_type == "D":
        cv1 = _reading(assembly.cv1, "CV1", validation.blockers)
        cv2 = _reading(assembly.cv2, "CV2", validation.blockers)

        if assembly.rv.strip():
            validation.blockers.append(
                "DC assembly contains an RV reading; assembly type and readings conflict."
            )

        if validation.blockers:
            return validation

        validation.result = (
            "PASS"
            if cv1 >= Decimal("1.0") and cv2 >= Decimal("1.0")
            else "FAIL"
        )

    elif assembly_type == "R":
        cv1 = _reading(assembly.cv1, "CV1", validation.blockers)
        cv2 = _reading(assembly.cv2, "CV2", validation.blockers)

        rv_source = assembly.rv.strip()
        rv_did_not_open = rv_source.upper() == "DNO"

        if rv_did_not_open:
            rv = None
        else:
            rv = _reading(rv_source, "RV", validation.blockers)

        if validation.blockers:
            return validation

        if rv_did_not_open:
            validation.buffer = None
            validation.result = "FAIL"
        else:
            validation.buffer = cv1 - rv
            validation.result = (
                "PASS"
                if (
                    cv1 >= Decimal("5.0")
                    and rv >= Decimal("2.0")
                    and validation.buffer >= Decimal("3.0")
                    and cv2 >= Decimal("1.0")
                )
                else "FAIL"
            )

    else:
        validation.blockers.append(
            f"No approved validation rule exists for assembly type {assembly.assembly_type!r}."
        )
        return validation

    if validation.result == "FAIL" and not assembly.remarks.strip():
        validation.blockers.append(
            "FAIL result requires a specific failure reason in Remarks."
        )

    return validation


def has_conway_failure_remark(remarks: str) -> bool:
    """A confirmation identifier alone is not a supplied failure explanation."""
    explanation = re.sub(
        r"\b(?:(?:CAW|CONWAY(?:\s+CORP)?)\s+)?CONF(?:IRMATION)?"
        r"\s*(?:(?:NUMBER|NO\.?)\s*)?[:#\-\s]*\d+\b",
        "", remarks, flags=re.IGNORECASE,
    )
    return bool(explanation.strip(" \t\r\n,;:-.#"))


def validate_assembly_for_form(
    assembly: Assembly,
    form: str,
) -> AssemblyValidation:
    """Apply route-specific validation without broadening global rules."""

    form_code = form.strip().upper()
    assembly_type = assembly.assembly_type.strip().upper()

    if form_code == "CC" and assembly_type == "R":
        validation = AssemblyValidation()
        cv1 = _reading(assembly.cv1, "CV1", validation.blockers)
        if validation.blockers:
            return validation
        if cv1 < Decimal("5.0"):
            if assembly.rv.strip():
                validation.blockers.append("Conway RPZA CV1 failure requires blank RV; the RV/Buffer branch terminates.")
            cv2 = _reading(assembly.cv2, "CV2", validation.blockers)
            if cv2 is not None and cv2 < Decimal("1.0"):
                validation.blockers.append("Conway RPZA CV1 failure requires passing CV2; combined failures are not approved.")
            if not has_conway_failure_remark(assembly.remarks):
                validation.blockers.append("Conway FAIL requires a supplied failure remark, not only a confirmation number.")
            if validation.blockers:
                return validation
            validation.result = "FAIL"
            validation.rpza_branch_state = RPZA_BRANCH_NOT_APPLICABLE
            validation.rpza_branch_reason = RPZA_BRANCH_REASON_CV1_FAILED
            return validation

    if form_code != "C" or assembly_type != "R":
        return validate_assembly(assembly)

    # Adopted CAW exception: a valid failing CV1 terminates the
    # downstream RV/Buffer branch. RV and Buffer are intentionally
    # not applicable, not missing required data.
    validation = AssemblyValidation()
    cv1 = _reading(assembly.cv1, "CV1", validation.blockers)

    if validation.blockers:
        return validation

    if cv1 >= Decimal("5.0"):
        return validate_assembly(assembly)

    if assembly.rv.strip():
        validation.blockers.append(
            "CAW RPZA CV1 failure must leave RV blank because "
            "the downstream RV/Buffer branch is not applicable."
        )
        return validation

    # CV2 is evaluated normally when a valid result is present.
    # A missing CV2 is not invented or inferred from the CV1 failure.
    if assembly.cv2.strip():
        _reading(assembly.cv2, "CV2", validation.blockers)

    if validation.blockers:
        return validation

    validation.result = "FAIL"
    validation.buffer = None
    validation.rpza_branch_state = RPZA_BRANCH_NOT_APPLICABLE
    validation.rpza_branch_reason = RPZA_BRANCH_REASON_CV1_FAILED

    return validation
