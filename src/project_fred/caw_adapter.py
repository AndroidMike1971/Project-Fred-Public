"""Adapter from Project Fred production models to CAW PDF data."""

from dataclasses import dataclass
import re

from project_fred.address import (
    AddressParseError,
    parse_address,
)
from project_fred.caw_pdf import CawReportData, select_caw_failure_case
from project_fred.models import Assembly, Location
from project_fred.validation import (
    CAW_RPZA_CV1_FAIL_REMARK,
    RPZA_BRANCH_NOT_APPLICABLE,
    RPZA_BRANCH_REASON_CV1_FAILED,
)


class CawAdapterError(ValueError):
    """Raised when CAW renderer data cannot be built safely."""


@dataclass(frozen=True)
class CawTechnicianConfig:
    """Technician/company/gauge information used on CAW reports."""

    tester_name: str
    att_number: str
    company_name: str
    tester_phone: str

    gauge_serial: str
    gauge_calibration_date: str


@dataclass(frozen=True)
class CawReportOptions:
    """Optional per-assembly CAW report settings."""

    installation_type: str = "Containment"

    account_number: str = ""
    meter_number: str = ""

    supply_pressure: str | None = None
    discharge_pressure: str | None = None

    # None means CAW renderer defaults this to assembly size.
    service_line_size: str | None = None

    # Explicit value overrides any CONF# found in Remarks.
    confirmation_number: str | None = None

    # None means normal assembly-type default.
    y_strainer_installed: bool | None = None

    blowoff_installed: bool = False

    installation_status: str = "existing"
    date_installed: str = ""
    installation_company: str = ""
    installation_company_phone: str = ""


CONFIRMATION_PATTERN = re.compile(
    r"\b(?:CAW\s+)?CONF(?:IRMATION)?\s*#?\s*[:\-]?\s*(\d+)\b",
    flags=re.IGNORECASE,
)


def _extract_confirmation(remarks: str) -> tuple[str, str]:
    """
    Return (confirmation_number, remaining_remarks).

    Example:
        "CONF# 0000000" -> ("0000000", "")
        "CONF# 0000000 NORTH RISER"
            -> ("0000000", "NORTH RISER")
    """

    remarks = remarks.strip()

    if not remarks:
        return "", ""

    match = CONFIRMATION_PATTERN.search(remarks)

    if not match:
        return "", remarks

    confirmation = match.group(1)

    remaining = (
        remarks[:match.start()]
        + " "
        + remarks[match.end():]
    )

    remaining = re.sub(
        r"\s+",
        " ",
        remaining,
    ).strip(" ,-;")

    return confirmation, remaining


def build_caw_report_data(
    location: Location,
    assembly: Assembly,
    config: CawTechnicianConfig,
    options: CawReportOptions | None = None,
    *,
    result: str = "PASS",
    rpza_branch_state: str | None = None,
    rpza_branch_reason: str | None = None,
) -> CawReportData:
    """
    Convert parsed Project Fred data into CAW renderer data.

    Normal Project Fred batch validation must occur before
    production execution.
    """

    if location.form.strip().upper() != "C":
        raise CawAdapterError(
            "CAW adapter requires Location.form='C'; "
            f"received {location.form!r}"
        )

    try:
        address = parse_address(location.address)
    except AddressParseError as exc:
        raise CawAdapterError(str(exc)) from exc

    if options is None:
        options = CawReportOptions()

    result = result.strip().upper()

    if result not in {"PASS", "FAIL"}:
        raise CawAdapterError(
            f"CAW adapter requires PASS or FAIL result; received {result!r}"
        )

    caw_cv1_failure = (
        result == "FAIL"
        and assembly.assembly_type.strip().upper() == "R"
        and rpza_branch_state == RPZA_BRANCH_NOT_APPLICABLE
        and rpza_branch_reason == RPZA_BRANCH_REASON_CV1_FAILED
    )

    mapped_failure = (
        result == "FAIL"
        and select_caw_failure_case(
            assembly.assembly_type, assembly.cv1, assembly.cv2, assembly.rv,
        )
    )

    if result == "FAIL" and not caw_cv1_failure and not mapped_failure:
        raise CawAdapterError(
            "CAW FAIL rendering is approved only for the adopted "
            "RPZA CV1-failure path and proof-backed isolated failures."
        )

    if caw_cv1_failure and assembly.rv.strip():
        raise CawAdapterError(
            "CAW RPZA CV1 failure must not carry an RV reading."
        )

    extracted_confirmation, source_remarks = _extract_confirmation(
        assembly.remarks
    )

    if mapped_failure and not source_remarks:
        raise CawAdapterError(
            "CAW failure requires a supplied failure remark "
            "in addition to any confirmation number."
        )

    remarks = (
        CAW_RPZA_CV1_FAIL_REMARK
        if caw_cv1_failure
        else source_remarks
    )

    confirmation = (
        options.confirmation_number
        if options.confirmation_number not in (None, "")
        else extracted_confirmation
    )

    service_address = (
        f"{address.street}, "
        f"{address.city}, "
        f"{address.state} "
        f"{address.postal_code}"
    )

    rv = (
        None
        if caw_cv1_failure
        else (
            assembly.rv
            if assembly.rv.strip()
            else None
        )
    )

    return CawReportData(
        date_of_test=location.date,
        test_time=location.time,

        customer_name=location.customer,
        service_address=service_address,
        business_type=location.business_type,

        service_type=assembly.service_type,
        assembly_type=assembly.assembly_type,

        size=assembly.size,
        manufacturer=assembly.make,
        model=assembly.model,
        serial_number=assembly.serial_number,
        assembly_location=assembly.location,
        height=assembly.height,
        freeze_protection=assembly.freeze_protection,

        cv1=assembly.cv1,
        rv=rv,
        cv2=assembly.cv2,

        tester_name=config.tester_name,
        att_number=config.att_number,
        company_name=config.company_name,
        tester_phone=config.tester_phone,

        gauge_serial=config.gauge_serial,
        gauge_calibration_date=config.gauge_calibration_date,

        account_number=options.account_number,
        meter_number=options.meter_number,

        installation_type=options.installation_type,

        supply_pressure=options.supply_pressure,
        discharge_pressure=options.discharge_pressure,

        service_line_size=options.service_line_size,

        confirmation_number=confirmation,

        y_strainer_installed=options.y_strainer_installed,
        blowoff_installed=options.blowoff_installed,

        installation_status=options.installation_status,
        date_installed=options.date_installed,
        installation_company=options.installation_company,
        installation_company_phone=(
            options.installation_company_phone
        ),

        remarks=remarks,

        passed=result == "PASS",
        rpza_branch_state=rpza_branch_state,
        rpza_branch_reason=rpza_branch_reason,
    )
