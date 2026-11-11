"""Adapter from Project Fred production models to Generic PDF data."""

from dataclasses import dataclass

from project_fred.address import (
    AddressParseError,
    parse_address,
)
from project_fred.generic_pdf import GenericReportData
from project_fred.models import Assembly, Location


class GenericAdapterError(ValueError):
    """Raised when Generic renderer data cannot be built safely."""


@dataclass(frozen=True)
class TechnicianGaugeConfig:
    """Technician and test-gauge information used on Generic reports."""

    tester_name: str
    att_number: str
    rt_number: str
    telephone: str

    gauge_make: str
    gauge_model: str
    gauge_serial: str
    gauge_calibration_date: str

    tester_signature: str | None = None


@dataclass(frozen=True)
class GenericReportOptions:
    """Optional per-assembly Generic report settings."""

    installation_type: str = "Containment"
    supply_pressure: str | None = None


def build_generic_report_data(
    location: Location,
    assembly: Assembly,
    config: TechnicianGaugeConfig,
    options: GenericReportOptions | None = None,
    *,
    result: str = "PASS",
) -> GenericReportData:
    """
    Convert parsed Project Fred data into Generic renderer data.

    This adapter does not validate hydraulic test results. Normal Project Fred
    validation must occur before production execution.
    """

    if location.form.strip().upper() != "G":
        raise GenericAdapterError(
            "Generic adapter requires Location.form='G'; "
            f"received {location.form!r}"
        )

    try:
        address = parse_address(location.address)
    except AddressParseError as exc:
        raise GenericAdapterError(str(exc)) from exc

    if options is None:
        options = GenericReportOptions()

    result = result.strip().upper()

    if result not in {"PASS", "FAIL"}:
        raise GenericAdapterError(
            f"Generic adapter requires PASS or FAIL result; received {result!r}"
        )

    rv = assembly.rv.strip() if assembly.rv.strip() else None

    signature = (
        config.tester_signature
        if config.tester_signature is not None
        else config.tester_name
    )

    return GenericReportData(
        date_of_test=location.date,

        customer_name=location.customer,
        street=address.street,
        city=address.city,
        state=address.state,
        postal_code=address.postal_code,

        service_type=assembly.service_type,
        assembly_type=assembly.assembly_type,

        size=assembly.size,
        manufacturer=assembly.make,
        model=assembly.model,
        serial_number=assembly.serial_number,
        assembly_location=assembly.location,

        cv1=assembly.cv1,
        rv=rv,
        cv2=assembly.cv2,

        gauge_make=config.gauge_make,
        gauge_model=config.gauge_model,
        gauge_serial=config.gauge_serial,
        gauge_calibration_date=config.gauge_calibration_date,

        tester_name=config.tester_name,
        att_number=config.att_number,
        rt_number=config.rt_number,
        telephone=config.telephone,

        signature_date=location.date,
        tester_signature=signature,

        installation_type=options.installation_type,
        supply_pressure=options.supply_pressure,

        remarks=assembly.remarks,

        passed=result == "PASS",
    )
