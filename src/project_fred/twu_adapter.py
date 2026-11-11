"""Adapter from parsed TWU Source Data to approved TWU PDF report data."""

from datetime import datetime

from project_fred.twu_parser import (
    TwuSourceData,
    normalize_twu_outcome,
)
from project_fred.twu_pdf import (
    TwuPdfError,
    TwuReportData,
    normalize_twu_reading,
    validate_twu_performance,
)


class TwuAdapterError(ValueError):
    """Raised when parsed TWU Source Data cannot be adapted safely."""


SUPPORTED_ASSEMBLIES = {"RPBA", "DCVA"}
SUPPORTED_RESULTS = {"PASS", "FAIL", "UATT"}
SUPPORTED_REASONS = {
    "ANNUAL",
    "NEW INSTALL",
    "REPLACEMENT",
}
SUPPORTED_GAUGE_USES = {
    "POTABLE",
    "NON-POTABLE",
}


def _required(value: str, label: str) -> str:
    value = value.strip()

    if not value:
        raise TwuAdapterError(
            f"TWU Source Data is missing required field: {label}."
        )

    return value


def _inspection_date(value: str, label: str):
    """Compare full dates using only the formats already accepted for filenames."""
    value = _required(value, label)
    for date_format in ("%m/%d/%Y", "%m/%d/%y"):
        try:
            return datetime.strptime(value, date_format).date()
        except ValueError:
            continue
    raise TwuAdapterError(f"TWU {label} cannot be interpreted safely: {value!r}.")


def _yes_no(value: str, label: str) -> bool:
    value = value.strip().upper()

    if value == "YES":
        return True

    if value == "NO":
        return False

    raise TwuAdapterError(
        f"TWU field {label} must be YES or NO; received {value!r}."
    )


def _join_lines(line1: str, line2: str) -> str:
    parts = [
        part.strip()
        for part in (line1, line2)
        if part.strip()
    ]
    return ", ".join(parts)


def _join_multiline(line1: str, line2: str) -> str:
    parts = [
        part.strip()
        for part in (line1, line2)
        if part.strip()
    ]
    return "\n".join(parts)


def _validate_common(source: TwuSourceData):
    if source.municipality.strip().upper() != "TWU":
        raise TwuAdapterError(
            "TWU adapter requires Municipality: TWU."
        )

    _required(
        source.customer_name,
        "Customer / Name of PWS",
    )
    _required(
        source.service_address_line1,
        "Service Address Line 1",
    )

    reason = _required(
        source.reason_for_test,
        "Reason for Test",
    ).upper()

    if reason not in SUPPORTED_REASONS:
        raise TwuAdapterError(
            "Unsupported TWU Reason for Test: "
            f"{source.reason_for_test!r}."
        )

    gauge_use = _required(
        source.gauge_use,
        "Gauge Use",
    ).upper()

    if gauge_use not in SUPPORTED_GAUGE_USES:
        raise TwuAdapterError(
            "Unsupported TWU Gauge Use: "
            f"{source.gauge_use!r}."
        )

    _required(
        source.gauge_make_model,
        "Gauge Make / Model",
    )
    _required(
        source.gauge_serial_number,
        "Gauge Serial Number",
    )
    _required(
        source.gauge_accuracy_date,
        "Gauge Accuracy Date",
    )

    _required(
        source.company_name,
        "Company Name",
    )
    _required(
        source.company_address_line1,
        "Company Address Line 1",
    )
    _required(
        source.company_phone,
        "Company Phone",
    )
    _required(
        source.licensed_tester,
        "Licensed Tester",
    )
    _required(
        source.tester_license,
        "Tester License",
    )


def adapt_twu(source: TwuSourceData) -> list[TwuReportData]:
    """
    Convert parsed TWU Source Data into one report-data object per assembly.

    TWU is a separate production path. No UPT Location/Assembly conversion
    occurs here.
    """

    _validate_common(source)

    if not source.assemblies:
        raise TwuAdapterError(
            "TWU Source Data contains no completed assembly blocks."
        )

    common_date = _inspection_date(source.test_date, "common Test Date")
    reports: list[TwuReportData] = []

    for assembly in source.assemblies:
        assembly_type = _required(
            assembly.assembly_type,
            f"Assembly {assembly.assembly_number} Type",
        ).upper()

        if assembly_type not in SUPPORTED_ASSEMBLIES:
            raise TwuAdapterError(
                "TWU Beta production currently supports only "
                "RPBA and DCVA; received "
                f"{assembly.assembly_type!r} in Assembly "
                f"{assembly.assembly_number}."
            )

        result = normalize_twu_outcome(_required(
            assembly.test_result,
            f"Assembly {assembly.assembly_number} Test Result",
        ))

        if result not in SUPPORTED_RESULTS:
            raise TwuAdapterError(
                "TWU Test Result must be PASS, FAIL, or UATT; received "
                f"{assembly.test_result!r}."
            )

        manufacturer = _required(
            assembly.manufacturer,
            f"Assembly {assembly.assembly_number} Manufacturer",
        )
        model = _required(
            assembly.model_number,
            f"Assembly {assembly.assembly_number} Model Number",
        )
        size = _required(
            assembly.size,
            f"Assembly {assembly.assembly_number} Size",
        )
        serial = _required(
            assembly.serial_number,
            f"Assembly {assembly.assembly_number} Serial Number",
        )
        location = _required(
            assembly.assembly_location,
            f"Assembly {assembly.assembly_number} Location",
        )
        serves = _required(
            assembly.assembly_serves,
            f"Assembly {assembly.assembly_number} Serves",
        )

        initial_date = (
            assembly.initial_date.strip()
            or source.test_date.strip()
        )

        _required(
            initial_date,
            f"Assembly {assembly.assembly_number} Test Date",
        )
        if _inspection_date(initial_date, f"Assembly {assembly.assembly_number} Test Date") != common_date:
            raise TwuAdapterError(
                f"TWU Assembly {assembly.assembly_number} Test Date {assembly.initial_date!r} "
                f"conflicts with common Test Date {source.test_date!r}. "
                "One inspection date is required per TWU production job."
            )

        initial_time = _required(
            assembly.initial_time,
            f"Assembly {assembly.assembly_number} Test Time",
        )
        if result == "UATT":
            first_check = assembly.first_check_reading.strip()
            second_check = assembly.second_check_reading.strip()
        else:
            first_check = _required(
                assembly.first_check_reading,
                f"Assembly {assembly.assembly_number} First Check Reading",
            )
            second_check = _required(
                assembly.second_check_reading,
                f"Assembly {assembly.assembly_number} Second Check Reading",
            )

        # Retain DCVA RV input so shared validation can reject it.
        relief_valve = assembly.relief_valve_reading.strip() or None

        if assembly_type == "RPBA":
            # Blank RV is admitted only if shared performance validation
            # recognizes the complete CV1 termination case.
            relief_valve = assembly.relief_valve_reading.strip()

        if any(
            getattr(assembly, field).strip()
            for field in (
                "air_inlet_reading",
                "air_inlet_condition",
                "check_valve_reading",
                "check_valve_condition",
                "after_repair_date",
                "after_repair_time",
                "after_repair_first_check",
                "after_repair_second_check",
                "after_repair_relief_valve",
                "after_repair_air_inlet",
                "after_repair_check_valve",
            )
        ):
            raise TwuAdapterError(
                f"TWU Assembly {assembly.assembly_number}: auxiliary and "
                "repair/retest fields are not approved for PASS, FAIL, or UATT."
            )

        try:
            if result != "UATT":
                first_check = normalize_twu_reading(first_check, "First Check")
                second_check = normalize_twu_reading(second_check, "Second Check")
            if relief_valve and relief_valve.upper() != "DNO":
                relief_valve = normalize_twu_reading(relief_valve, "Relief Valve")
        except TwuPdfError as exc:
            raise TwuAdapterError(
                f"TWU Assembly {assembly.assembly_number}: {exc}"
            ) from exc

        report = TwuReportData(
            customer_name=source.customer_name.strip(),
            service_address=_join_lines(
                source.service_address_line1,
                source.service_address_line2,
            ),

            assembly_type=assembly_type,
            manufacturer=manufacturer,
            model=model,
            size=size,
            serial_number=serial,
            assembly_location=location,
            assembly_serves=serves,

            reason_for_test=source.reason_for_test.strip().upper(),
            code_compliant=_yes_no(
                assembly.code_compliant,
                "Installed According to Manufacturer Recommendations "
                "and Local Codes",
            ),
            auxiliary_supply=_yes_no(
                assembly.auxiliary_supply,
                "Installed on Non-Potable or Auxiliary Water Supply",
            ),

            initial_date=initial_date,
            initial_time=initial_time,
            first_check=first_check,
            second_check=second_check,
            relief_valve=relief_valve,
            first_check_condition=assembly.first_check_condition.strip(),
            second_check_condition=assembly.second_check_condition.strip(),
            relief_valve_condition=assembly.relief_valve_condition.strip(),

            repairs_main=assembly.repairs_made.strip(),
            # Preserve technician FAIL remarks verbatim; shared validation decides validity.
            remarks=assembly.remarks if result in {"FAIL", "UATT"} else assembly.remarks.strip(),
            passed=None if result == "UATT" else result == "PASS",
            outcome=result,

            gauge_use=source.gauge_use.strip().upper(),
            gauge_make_model=source.gauge_make_model.strip(),
            gauge_serial=source.gauge_serial_number.strip(),
            gauge_accuracy_date=source.gauge_accuracy_date.strip(),

            company_name=source.company_name.strip(),
            company_address=_join_multiline(
                source.company_address_line1,
                source.company_address_line2,
            ),
            company_phone=source.company_phone.strip(),

            tester_name=source.licensed_tester.strip(),
            tester_signature=source.licensed_tester.strip(),
            tester_license=source.tester_license.strip(),
            tester_license_expiration="",
        )

        try:
            validate_twu_performance(report)
        except TwuPdfError as exc:
            raise TwuAdapterError(
                f"TWU Assembly {assembly.assembly_number}: {exc}"
            ) from exc

        reports.append(report)

    return reports
