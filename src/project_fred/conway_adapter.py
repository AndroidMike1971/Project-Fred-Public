"""Adapter from Project Fred production models to Conway Corp PDF data."""

from dataclasses import dataclass

from project_fred.address import (
    AddressParseError,
    parse_address,
)
from project_fred.conway_pdf import ConwayReportData, select_conway_failure_case
from project_fred.models import Assembly, Location
from project_fred.validation import has_conway_failure_remark


class ConwayAdapterError(ValueError):
    """Raised when Conway renderer data cannot be built safely."""


@dataclass(frozen=True)
class ConwayTechnicianConfig:
    """Technician/gauge information used on Conway Corp reports."""

    tester_name: str
    att_number: str
    tester_phone: str
    gauge_calibration_date: str

    # Conway proof uses the technician name as signature by default.
    signature_name: str = ""


@dataclass(frozen=True)
class ConwayReportOptions:
    """Optional per-assembly Conway Corp report settings."""

    account_number: str = ""
    meter_number: str = ""
    customer_phone: str = ""

    supply_pressure: str | None = None
    discharge_pressure: str | None = None

    # Explicit application classification. When omitted, only mappings
    # that are positively supported by Source Data are resolved:
    # F -> fire, I -> irrigation, or an exact application label from
    # Location.business_type.
    application_type: str | None = None

    flood_protection: bool | None = None
    new_installation: bool | None = None

    installation_company: str = ""
    installer_name: str = ""
    date_installed: str = ""


APPLICATION_TYPES = {
    "commercial",
    "industrial",
    "irrigation",
    "fire",
    "residential",
    "other",
}


def _resolve_application_type(
    location: Location,
    assembly: Assembly,
    options: ConwayReportOptions,
) -> str:
    """
    Resolve Conway application classification without guessing.

    Explicit per-report options take priority.

    Otherwise:
    - FIRE service maps directly to Conway Fire.
    - IRR service maps directly to Conway Irrigation.
    - An exact supported Location.business_type label is accepted.
    - Ambiguous DOM classifications STOP and require explicit input.
    """

    explicit = (
        options.application_type.strip().lower()
        if options.application_type
        else ""
    )

    if explicit:
        if explicit not in APPLICATION_TYPES:
            raise ConwayAdapterError(
                "Unsupported Conway application type: "
                f"{options.application_type!r}"
            )
        return explicit

    service = assembly.service_type.strip().upper()

    if service == "F":
        return "fire"

    if service == "I":
        return "irrigation"

    business_type = location.business_type.strip().lower()

    if business_type in APPLICATION_TYPES:
        return business_type

    raise ConwayAdapterError(
        "Conway application type cannot be determined safely from "
        f"service_type={assembly.service_type!r} and "
        f"business_type={location.business_type!r}. "
        "Supply ConwayReportOptions(application_type=...)."
    )


def build_conway_report_data(
    location: Location,
    assembly: Assembly,
    config: ConwayTechnicianConfig,
    options: ConwayReportOptions | None = None,
    *,
    result: str = "PASS",
    rpza_branch_state: str | None = None,
    rpza_branch_reason: str | None = None,
) -> ConwayReportData:
    """
    Convert parsed Project Fred data into Conway renderer data.

    Normal Project Fred batch validation must occur before
    production execution.
    """

    if location.form.strip().upper() != "CC":
        raise ConwayAdapterError(
            "Conway adapter requires Location.form='CC'; "
            f"received {location.form!r}"
        )

    try:
        address = parse_address(location.address)
    except AddressParseError as exc:
        raise ConwayAdapterError(str(exc)) from exc

    if options is None:
        options = ConwayReportOptions()

    result = result.strip().upper()
    if result not in {"PASS", "FAIL"}:
        raise ConwayAdapterError("Conway requires a PASS or FAIL result.")
    flood_protection = options.flood_protection
    if result == "FAIL":
        if select_conway_failure_case(
            assembly.assembly_type, assembly.cv1, assembly.cv2, assembly.rv,
            rpza_branch_state, rpza_branch_reason,
        ) is None:
            raise ConwayAdapterError("Conway failure is not an approved isolated case.")
        if not has_conway_failure_remark(assembly.remarks):
            raise ConwayAdapterError("Conway FAIL requires a supplied failure remark, not only a confirmation number.")
        if flood_protection is False:
            raise ConwayAdapterError("Approved Conway FAIL reports require Flooding Yes; explicit No conflicts.")
        if flood_protection is None:
            flood_protection = True

    application_type = _resolve_application_type(
        location,
        assembly,
        options,
    )

    service_address = (
        f"{address.street}, "
        f"{address.city}, "
        f"{address.state} "
        f"{address.postal_code}"
    )

    rv = (
        assembly.rv
        if assembly.rv.strip()
        else None
    )

    return ConwayReportData(
        date_of_test=location.date,
        test_time=location.time,

        customer_name=location.customer,
        service_address=service_address,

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

        application_type=application_type,

        tester_name=config.tester_name,
        signature_name=(
            config.signature_name
            if config.signature_name
            else config.tester_name
        ),
        tester_phone=config.tester_phone,
        att_number=config.att_number,
        gauge_calibration_date=config.gauge_calibration_date,

        account_number=options.account_number,
        meter_number=options.meter_number,
        customer_phone=options.customer_phone,

        supply_pressure=options.supply_pressure,
        discharge_pressure=options.discharge_pressure,

        flood_protection=flood_protection,
        new_installation=options.new_installation,

        installation_company=options.installation_company,
        installer_name=options.installer_name,
        date_installed=options.date_installed,

        remarks=assembly.remarks,

        passed=result == "PASS",
        rpza_branch_state=rpza_branch_state,
        rpza_branch_reason=rpza_branch_reason,
    )
