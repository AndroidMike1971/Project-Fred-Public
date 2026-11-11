"""Texarkana Water Utilities PDF rendering for Project Fred."""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from io import BytesIO
from pathlib import Path
import re

from pypdf import PdfReader, PdfWriter
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfgen import canvas


class TwuPdfError(ValueError):
    """Raised when a TWU report cannot be rendered safely."""


@dataclass
class TwuReportData:
    # Customer / common information
    customer_name: str
    service_address: str
    mailing_address: str = ""

    # Assembly
    assembly_type: str = ""   # RPBA or DCVA only for initial Beta support
    manufacturer: str = ""
    model: str = ""
    size: str = ""
    serial_number: str = ""
    assembly_location: str = ""
    assembly_serves: str = ""

    # Reason / installation questions
    reason_for_test: str = "ANNUAL"  # ANNUAL / NEW INSTALL / REPLACEMENT
    code_compliant: bool | None = None
    auxiliary_supply: bool | None = None

    # Initial test
    initial_date: str = ""
    initial_time: str = ""
    first_check: str = ""
    second_check: str = ""
    relief_valve: str | None = None
    first_check_condition: str = ""
    second_check_condition: str = ""
    relief_valve_condition: str = ""

    # Repairs
    repairs_main: str = "NONE"

    # Remarks / result
    remarks: str = ""
    passed: bool | None = True

    # Gauge
    gauge_use: str = "POTABLE"  # POTABLE / NON-POTABLE
    gauge_make_model: str = ""
    gauge_serial: str = ""
    gauge_accuracy_date: str = ""

    # Company / tester
    company_name: str = ""
    company_address: str = ""
    company_phone: str = ""
    tester_name: str = ""
    tester_signature: str = ""
    tester_license: str = ""
    tester_license_expiration: str = ""

    # Unsupported source content retained for direct CV1 admission checks.
    air_inlet_reading: str = ""
    air_inlet_condition: str = ""
    check_valve_reading: str = ""
    check_valve_condition: str = ""
    after_repair_date: str = ""
    after_repair_time: str = ""
    after_repair_first_check: str = ""
    after_repair_second_check: str = ""
    after_repair_relief_valve: str = ""
    after_repair_air_inlet: str = ""
    after_repair_check_valve: str = ""

    # Explicit third outcome; blank retains legacy Boolean PASS/FAIL callers.
    outcome: str = ""


# --------------------------------------------------
# Approved TWU v0.3 rectangles
# --------------------------------------------------

R = {
    "customer": [159.0, 714.0, 378.0, 726.0],
    "mailing_address": [188.0, 688.5, 378.0, 701.0],
    "service_address": [183.6, 663.8, 586.08, 675.2],

    "manufacturer_main": [168.48, 563.4, 234.0, 573.12],
    "model_main": [168.48, 551.16, 234.0, 560.88],
    "serial_main": [168.48, 538.56, 234.0, 548.64],
    "size_main": [460.8, 563.4, 498.6, 573.12],
    "location": [435.6, 551.16, 585.36, 560.88],
    "serves": [435.6, 538.56, 585.36, 548.64],

    "initial_date": [88.56, 379.5, 129.6, 390.0],
    "initial_time": [88.56, 367.6, 129.6, 378.1],
    "initial_first": [165.6, 391.4, 188.28, 401.84],
    "initial_second": [241.2, 391.4, 264.96, 401.84],
    "initial_relief": [326.16, 391.4, 346.32, 401.84],

    "repair_main": [163.8, 328.68, 585.36, 346.32],

    # v0.3 approved lower-block adjustments
    "gauge_make_model": [135.8, 214.03998, 259.28, 224.12],
    "gauge_serial": [296.64, 213.83997, 382.32, 223.91999],
    "gauge_accuracy": [511.2, 213.83997, 585.36, 223.91999],

    "remarks_1": [134.0, 193.0, 589.0, 205.59998],
    "remarks_2": [91.0, 183.20001, 585.0, 196.0],
    "remarks_3": [91.0, 170.5, 585.0, 183.20001],

    "company_name": [160.2, 141.12, 277.2, 160.20001],
    "company_address": [160.2, 115.20001, 277.2, 137.52002],
    "company_phone": [160.2, 91.44, 277.2, 109.79999],

    "tester_print": [442.8, 141.12, 585.36, 160.20001],
    "tester_signature": [441.0, 115.20001, 585.36, 137.52002],
    "tester_license": [401.4, 101.160037, 585.36, 111.599979],
    "tester_expiration": [401.4, 88.0, 585.36, 98.08002],
}


C = {
    "rpba": [66.0, 614.16, 74.88, 623.04],
    "dcva": [66.0, 599.04, 74.88, 607.92],

    "reason_new": [167.76, 508.56, 176.4, 517.2],
    "reason_existing": [240.48, 508.56, 249.36, 517.2],
    "reason_replacement": [344.88, 508.56, 353.76, 517.2],

    "code_yes": [498.72, 493.44, 507.6, 502.08],
    "code_no": [539.52, 493.44, 548.16, 502.08],
    "aux_yes": [498.72, 478.32, 507.6, 486.96],
    "aux_no": [539.52, 478.32, 548.16, 486.96],

    "pass": [105.36, 430.8, 114.24, 439.68],
    "fail": [105.12, 411.36, 113.76, 420.24],

    "initial_first_closed": [190.56, 379.92, 199.44, 388.8],
    "initial_first_leaked": [190.32, 365.28, 198.96, 374.16],
    "initial_second_closed": [265.68, 379.92, 274.56, 388.8],
    "initial_second_leaked": [265.44, 365.28, 274.32, 374.16],
    "initial_relief_dno": [318.96, 358.32, 327.84, 366.96],

    "gauge_potable": [345.12, 228.47998, 354.0, 237.35999],
    "gauge_non_potable": [492.48, 228.47998, 501.36, 237.35999],
}


def _draw_text_box(c, rect, value, size=8, xpad=2):
    if value in (None, ""):
        return

    value = str(value)
    x1, y1, x2, y2 = rect
    height = y2 - y1
    max_width = (x2 - x1) - (2 * xpad)

    font = "Helvetica"
    font_size = size

    while (
        font_size > 5.5
        and pdfmetrics.stringWidth(value, font, font_size) > max_width
    ):
        font_size -= 0.5

    if pdfmetrics.stringWidth(value, font, font_size) > max_width:
        raise TwuPdfError(
            "TWU text is too long for the approved field: "
            f"{value!r}"
        )

    c.setFont(font, font_size)
    c.drawString(
        x1 + xpad,
        y1 + ((height - font_size) / 2) + 1.6,
        value,
    )


def _draw_multiline_text_box(
    c,
    rect,
    value,
    size=7,
    xpad=2,
    ypad=2,
    max_lines=2,
):
    """Draw explicit newline-separated text inside a taller approved field."""

    if value in (None, ""):
        return

    lines = str(value).splitlines()

    if len(lines) > max_lines:
        raise TwuPdfError(
            "TWU multiline text exceeds the approved line count: "
            f"{value!r}"
        )

    x1, y1, x2, y2 = rect
    max_width = (x2 - x1) - (2 * xpad)

    fitted = []

    for line in lines:
        font_size = size

        while (
            font_size > 5.5
            and pdfmetrics.stringWidth(
                line,
                "Helvetica",
                font_size,
            ) > max_width
        ):
            font_size -= 0.5

        if pdfmetrics.stringWidth(
            line,
            "Helvetica",
            font_size,
        ) > max_width:
            raise TwuPdfError(
                "TWU text is too long for the approved multiline field: "
                f"{line!r}"
            )

        fitted.append((line, font_size))

    line_gap = 1.5
    total_height = sum(font_size for _, font_size in fitted)
    total_height += line_gap * (len(fitted) - 1)

    available_height = (y2 - y1) - (2 * ypad)

    if total_height > available_height:
        raise TwuPdfError(
            "TWU multiline text is too tall for the approved field."
        )

    baseline = y2 - ypad - fitted[0][1]

    for index, (line, font_size) in enumerate(fitted):
        c.setFont("Helvetica", font_size)
        c.drawString(
            x1 + xpad,
            baseline,
            line,
        )

        if index + 1 < len(fitted):
            next_size = fitted[index + 1][1]
            baseline -= next_size + line_gap


def _draw_check(c, rect):
    x1, y1, x2, y2 = rect
    width = x2 - x1
    height = y2 - y1
    cx = (x1 + x2) / 2
    cy = (y1 + y2) / 2
    s = min(width, height)

    c.setLineWidth(1.15)
    c.setLineCap(1)

    c.line(
        cx - 0.24 * s,
        cy - 0.01 * s,
        cx - 0.07 * s,
        cy - 0.18 * s,
    )
    c.line(
        cx - 0.07 * s,
        cy - 0.18 * s,
        cx + 0.27 * s,
        cy + 0.22 * s,
    )


def _draw_multiline_remarks(c, remarks: str):
    if not remarks:
        return

    # Keep production conservative. One short logical line is supported
    # for now; longer remarks will be expanded only after approval.
    _draw_text_box(
        c,
        R["remarks_1"],
        remarks,
        size=8,
    )


def normalize_twu_reading(value: str | None, name: str) -> str:
    """Validate a finite reading and floor negative gauge values to zero."""
    source = (value or "").strip()
    if not source:
        raise TwuPdfError(f"TWU {name} reading is missing.")
    try:
        reading = Decimal(source)
    except InvalidOperation as exc:
        raise TwuPdfError(f"TWU {name} reading is not numeric: {source!r}.") from exc
    if not reading.is_finite():
        raise TwuPdfError(f"TWU {name} reading must be finite: {source!r}.")
    return "0" if reading < 0 or (reading.is_signed() and reading == 0) else source


def _reading(value: str | None, name: str) -> Decimal:
    return Decimal(normalize_twu_reading(value, name))


def _has_failure_remark(value: str) -> bool:
    remark = value.strip()
    if not any(char.isalpha() for char in remark):
        return False
    if remark.upper() in {"NONE", "N/A", "NA", "UNKNOWN", "FAIL", "FAILED"}:
        return False
    return not re.fullmatch(
        r"(?:(?:TWU\s+)?CONF(?:IRMATION)?\s*(?:NO\.?|NUMBER)?\s*[:#-]?\s*\w+\s*)+",
        remark,
        flags=re.IGNORECASE,
    )


def get_twu_outcome(data: TwuReportData) -> str:
    """Resolve a canonical outcome, rejecting contradictory legacy flags."""
    outcome = data.outcome.strip().upper()
    if not outcome:
        if type(data.passed) is not bool:
            raise TwuPdfError("TWU requires an explicit outcome for UATT.")
        return "PASS" if data.passed else "FAIL"
    expected_flag = {"PASS": True, "FAIL": False, "UATT": None}
    if outcome not in expected_flag or data.passed is not expected_flag[outcome]:
        raise TwuPdfError("TWU outcome conflicts with its PASS/FAIL flag or is unsupported.")
    return outcome


def _has_uatt_reason(value: str) -> bool:
    reason = value.strip().strip(" .,:;!?-")
    # Outcome wording alone (including punctuation) does not explain inability.
    reason = re.sub(r"^(?:(?:UNABLE TO TEST|UATT|UTT)\b[\s:;,.!?-]*)+", "", reason,
                    flags=re.IGNORECASE)
    if not _has_failure_remark(reason):
        return False
    # Recognize wording made entirely of outcomes/status, including combinations
    # such as "Assembly Passed" and "PASS / FAIL". This is a rejection check,
    # not a vocabulary requirement for free-form technician explanations.
    status_words = {
        "ASSEMBLY", "TEST", "RESULT", "STATUS", "IS", "WAS", "HAS", "BEEN",
        "PASS", "PASSED", "FAIL", "FAILED", "UATT", "UTT", "UNABLE", "TO",
        "NONE", "N", "A", "NA", "UNKNOWN",
    }
    words = re.findall(r"\w+", reason.upper())
    return not set(words).issubset(status_words)


def validate_twu_performance(data: TwuReportData) -> str:
    """Validate supported TWU results without changing submitted readings."""
    assembly = data.assembly_type.strip().upper()
    outcome = get_twu_outcome(data)
    if outcome == "UATT":
        if assembly not in {"RPBA", "DCVA"}:
            raise TwuPdfError("TWU UATT supports only RPBA and DCVA.")
        if not _has_uatt_reason(data.remarks):
            raise TwuPdfError("TWU UATT requires a supplied factual reason; no fallback is authorized.")
        if data.repairs_main.strip().upper() != "NONE":
            raise TwuPdfError("TWU UATT requires Repairs NONE and no repair activity.")
        if any(
            (getattr(data, field) or "").strip()
            for field in (
                "first_check", "first_check_condition", "second_check", "second_check_condition",
                "relief_valve", "relief_valve_condition", "air_inlet_reading", "air_inlet_condition",
                "check_valve_reading", "check_valve_condition", "after_repair_date", "after_repair_time",
                "after_repair_first_check", "after_repair_second_check", "after_repair_relief_valve",
                "after_repair_air_inlet", "after_repair_check_valve",
            )
        ):
            raise TwuPdfError("TWU UATT requires blank hydraulic, auxiliary, and retest fields.")
        return "UATT"
    first = _reading(data.first_check, "First Check")
    second = _reading(data.second_check, "Second Check")
    first_condition = data.first_check_condition.strip().upper()
    second_condition = data.second_check_condition.strip().upper()
    relief_condition = data.relief_valve_condition.strip().upper()
    relief_dno = (data.relief_valve or "").strip().upper() == "DNO"

    if assembly == "DCVA":
        if (data.relief_valve or "").strip() or relief_condition:
            raise TwuPdfError("TWU DCVA must leave Relief Valve reading and condition blank.")
        # Recognize the approved combined case before isolated CV1 admission.
        if first < Decimal("1.0") and second < Decimal("1.0"):
            if (
                outcome != "FAIL"
                or first_condition != "LEAKED"
                or second_condition != "LEAKED"
                or data.repairs_main.strip().upper() != "NONE"
                or (data.remarks.strip() and not _has_failure_remark(data.remarks))
                or any(
                    getattr(data, field).strip()
                    for field in (
                        "air_inlet_reading", "air_inlet_condition",
                        "check_valve_reading", "check_valve_condition",
                        "after_repair_date", "after_repair_time",
                        "after_repair_first_check", "after_repair_second_check",
                        "after_repair_relief_valve", "after_repair_air_inlet",
                        "after_repair_check_valve",
                    )
                )
            ):
                raise TwuPdfError(
                    "TWU combined DCVA CV1 + CV2 FAIL requires the approved combined state."
                )
            return "DCVA_CV1_CV2_FAIL"
        if first < Decimal("1.0"):
            if (
                data.passed
                or first_condition != "LEAKED"
                or second < Decimal("1.0")
                or second_condition != "CLOSED TIGHT"
                or data.repairs_main.strip().upper() != "NONE"
                or (data.remarks.strip() and not _has_failure_remark(data.remarks))
                or any(
                    getattr(data, field).strip()
                    for field in (
                        "air_inlet_reading", "air_inlet_condition",
                        "check_valve_reading", "check_valve_condition",
                        "after_repair_date", "after_repair_time",
                        "after_repair_first_check", "after_repair_second_check",
                        "after_repair_relief_valve", "after_repair_air_inlet",
                        "after_repair_check_valve",
                    )
                )
            ):
                raise TwuPdfError(
                    "TWU DCVA CV1 FAIL requires the approved isolated CV1 failure state."
                )
            return "DCVA_CV1_FAIL"
        first_passes = first >= Decimal("1.0")
    elif assembly == "RPBA":
        # Evaluate effective CV1 before interpreting any downstream RV state.
        if first < Decimal("5.0") and second < Decimal("1.0"):
            if (
                outcome != "FAIL"
                or first_condition != "LEAKED"
                or (data.relief_valve or "").strip()
                or relief_condition
                or second_condition != "LEAKED"
                or data.repairs_main.strip().upper() != "NONE"
                or (data.remarks.strip() and not _has_failure_remark(data.remarks))
                or any(
                    getattr(data, field).strip()
                    for field in (
                        "air_inlet_reading", "air_inlet_condition",
                        "check_valve_reading", "check_valve_condition",
                        "after_repair_date", "after_repair_time",
                        "after_repair_first_check", "after_repair_second_check",
                        "after_repair_relief_valve", "after_repair_air_inlet",
                        "after_repair_check_valve",
                    )
                )
            ):
                raise TwuPdfError(
                    "TWU combined RPBA CV1 + CV2 FAIL requires the approved combined state."
                )
            # Distinct from DNO and ordinary missing/incomplete RV data.
            return "RPBA_CV1_CV2_FAIL"
        if first < Decimal("5.0"):
            if (
                data.passed
                or first_condition != "LEAKED"
                or (data.relief_valve or "").strip()
                or relief_condition
                or second < Decimal("1.0")
                or second_condition != "CLOSED TIGHT"
                or data.repairs_main.strip().upper() != "NONE"
                or (data.remarks.strip() and not _has_failure_remark(data.remarks))
                or any(
                    getattr(data, field).strip()
                    for field in (
                        "air_inlet_reading", "air_inlet_condition",
                        "check_valve_reading", "check_valve_condition",
                        "after_repair_date", "after_repair_time",
                        "after_repair_first_check", "after_repair_second_check",
                        "after_repair_relief_valve", "after_repair_air_inlet",
                        "after_repair_check_valve",
                    )
                )
            ):
                raise TwuPdfError(
                    "TWU RPBA CV1 FAIL requires the approved CV1 termination state."
                )
            # Distinct from DNO and ordinary missing/incomplete RV data.
            return "RPBA_CV1_TERMINATION_FAIL"
        if relief_dno:
            if relief_condition not in {"", "DID NOT OPEN"}:
                raise TwuPdfError("TWU DNO conflicts with the supplied Relief Valve Condition.")
            first_passes = True
        else:
            relief = _reading(data.relief_valve, "Relief Valve")
            first_passes = (
                first >= Decimal("5.0")
                and relief >= Decimal("2.0")
                and first - relief >= Decimal("3.0")
            )
            if relief_condition != "OPENED":
                raise TwuPdfError("TWU RPBA requires Relief Valve Condition OPENED for supported results.")
            # CV1 has passed; admit only the approved pressure-difference state.
            if first - relief < Decimal("3.0"):
                if (
                    outcome != "FAIL"
                    or first_condition != "CLOSED TIGHT"
                    or second < Decimal("1.0")
                    or second_condition != "CLOSED TIGHT"
                    or data.repairs_main.strip().upper() != "NONE"
                    or (data.remarks.strip() and not _has_failure_remark(data.remarks))
                    or any(
                        getattr(data, field).strip()
                        for field in (
                            "air_inlet_reading", "air_inlet_condition",
                            "check_valve_reading", "check_valve_condition",
                            "after_repair_date", "after_repair_time",
                            "after_repair_first_check", "after_repair_second_check",
                            "after_repair_relief_valve", "after_repair_air_inlet",
                            "after_repair_check_valve",
                        )
                    )
                ):
                    raise TwuPdfError(
                        "TWU pressure-difference FAIL requires the approved isolated state."
                    )
                return "RPBA_PRESSURE_DIFFERENCE_FAIL"
            # Admit only the separately approved numeric-RV + CV2 combination.
            if relief < Decimal("2.0") and second < Decimal("1.0"):
                if (
                    outcome != "FAIL"
                    or first_condition != "CLOSED TIGHT"
                    or second_condition != "LEAKED"
                    or first - relief < Decimal("3.0")
                    or data.repairs_main.strip().upper() != "NONE"
                    or (data.remarks.strip() and not _has_failure_remark(data.remarks))
                    or any(
                        getattr(data, field).strip()
                        for field in (
                            "air_inlet_reading", "air_inlet_condition",
                            "check_valve_reading", "check_valve_condition",
                            "after_repair_date", "after_repair_time",
                            "after_repair_first_check", "after_repair_second_check",
                            "after_repair_relief_valve", "after_repair_air_inlet",
                            "after_repair_check_valve",
                        )
                    )
                ):
                    raise TwuPdfError(
                        "TWU numeric Relief Valve + CV2 FAIL requires the approved combined state."
                    )
                return "RPBA_NUMERIC_RV_CV2_FAIL"
            if relief < Decimal("2.0"):
                if (
                    data.passed
                    or first_condition != "CLOSED TIGHT"
                    or second < Decimal("1.0")
                    or second_condition != "CLOSED TIGHT"
                    or first - relief < Decimal("3.0")
                    or data.repairs_main.strip().upper() != "NONE"
                    or (data.remarks.strip() and not _has_failure_remark(data.remarks))
                    or any(
                        getattr(data, field).strip()
                        for field in (
                            "air_inlet_reading", "air_inlet_condition",
                            "check_valve_reading", "check_valve_condition",
                            "after_repair_date", "after_repair_time",
                            "after_repair_first_check", "after_repair_second_check",
                            "after_repair_relief_valve", "after_repair_air_inlet",
                            "after_repair_check_valve",
                        )
                    )
                ):
                    raise TwuPdfError(
                        "TWU numeric Relief Valve FAIL requires the approved isolated state."
                    )
                return "RPBA_NUMERIC_RV_FAIL"
    else:
        raise TwuPdfError(f"Unsupported TWU assembly type: {data.assembly_type!r}.")

    if first_condition != "CLOSED TIGHT":
        raise TwuPdfError("TWU supported results require First Check Condition CLOSED TIGHT.")
    if not first_passes:
        raise TwuPdfError("TWU First Check or Relief Valve fails; this result is not approved for production.")

    if relief_dno:
        if data.passed:
            raise TwuPdfError("TWU DNO requires overall FAIL.")
        expected_second_condition = "CLOSED TIGHT" if second >= Decimal("1.0") else "LEAKED"
        if second_condition != expected_second_condition:
            raise TwuPdfError("TWU DNO Second Check condition conflicts with its reading.")
        if not _has_failure_remark(data.remarks):
            raise TwuPdfError("TWU FAIL requires a supplied factual failure remark.")
        if data.repairs_main.strip().upper() != "NONE":
            raise TwuPdfError("TWU DNO requires Repairs NONE and no repair workflow.")
        return "RPBA_DNO_CV2_PASS" if second >= Decimal("1.0") else "RPBA_DNO_CV2_FAIL"

    if data.passed:
        if second < Decimal("1.0") or second_condition != "CLOSED TIGHT":
            raise TwuPdfError("TWU PASS requires a passing Second Check and CLOSED TIGHT condition.")
        return "PASS"

    if second >= Decimal("1.0") or second_condition != "LEAKED":
        raise TwuPdfError("TWU FAIL is approved only for an isolated leaking Second Check below 1.0.")
    if not _has_failure_remark(data.remarks):
        raise TwuPdfError("TWU FAIL requires a supplied factual failure remark.")
    if data.repairs_main.strip().upper() != "NONE":
        raise TwuPdfError("TWU approved CV2 FAIL cases require Repairs NONE and no repair workflow.")
    return f"{assembly}_CV2_FAIL"


def _validate(data: TwuReportData):
    assembly = data.assembly_type.strip().upper()
    reason = data.reason_for_test.strip().upper()
    gauge_use = data.gauge_use.strip().upper()

    if assembly not in {"RPBA", "DCVA"}:
        raise TwuPdfError(
            "TWU Beta renderer currently supports only RPBA and DCVA; "
            f"received {data.assembly_type!r}"
        )

    if reason not in {
        "ANNUAL",
        "NEW INSTALL",
        "REPLACEMENT",
    }:
        raise TwuPdfError(
            "Unsupported TWU reason for test: "
            f"{data.reason_for_test!r}"
        )

    if gauge_use not in {
        "POTABLE",
        "NON-POTABLE",
    }:
        raise TwuPdfError(
            "Unsupported TWU gauge use: "
            f"{data.gauge_use!r}"
        )

    if data.code_compliant is None:
        raise TwuPdfError(
            "TWU installation code-compliance answer is required."
        )

    if data.auxiliary_supply is None:
        raise TwuPdfError(
            "TWU auxiliary/non-potable supply answer is required."
        )

    return validate_twu_performance(data)


def render_twu_report(
    blank_path: str | Path,
    output_path: str | Path,
    data: TwuReportData,
):
    """Render one flattened, approved TWU RPBA or DCVA report."""

    performance_case = _validate(data)

    blank_path = Path(blank_path)
    output_path = Path(output_path)

    if not blank_path.exists():
        raise TwuPdfError(
            f"TWU Blank Master not found: {blank_path}"
        )

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    assembly = data.assembly_type.strip().upper()
    reason = data.reason_for_test.strip().upper()
    gauge_use = data.gauge_use.strip().upper()

    buffer = BytesIO()
    c = canvas.Canvas(
        buffer,
        pagesize=(612, 792),
    )

    # Customer / assembly
    _draw_text_box(c, R["customer"], data.customer_name, size=8.5)
    _draw_text_box(c, R["mailing_address"], data.mailing_address, size=8)
    _draw_text_box(c, R["service_address"], data.service_address, size=8)

    _draw_text_box(c, R["manufacturer_main"], data.manufacturer, size=8)
    _draw_text_box(c, R["model_main"], data.model, size=8)
    _draw_text_box(c, R["serial_main"], data.serial_number, size=8)
    _draw_text_box(c, R["size_main"], data.size, size=8)
    _draw_text_box(c, R["location"], data.assembly_location, size=8)
    _draw_text_box(c, R["serves"], data.assembly_serves, size=8)

    # Test
    _draw_text_box(c, R["initial_date"], data.initial_date, size=7)
    _draw_text_box(c, R["initial_time"], data.initial_time, size=7)
    if performance_case != "UATT":
        _draw_text_box(c, R["initial_first"], normalize_twu_reading(data.first_check, "First Check"), size=8)
        _draw_text_box(c, R["initial_second"], normalize_twu_reading(data.second_check, "Second Check"), size=8)

    if (
        assembly == "RPBA"
        and performance_case not in {"UATT", "RPBA_CV1_TERMINATION_FAIL", "RPBA_CV1_CV2_FAIL"}
        and not performance_case.startswith("RPBA_DNO_")
    ):
        _draw_text_box(
            c,
            R["initial_relief"],
            normalize_twu_reading(data.relief_valve, "Relief Valve"),
            size=8,
        )

    repairs_text = (
        "None" if performance_case in {"RPBA_PRESSURE_DIFFERENCE_FAIL", "RPBA_CV1_CV2_FAIL", "RPBA_NUMERIC_RV_CV2_FAIL", "UATT", "DCVA_CV1_CV2_FAIL", "DCVA_CV1_FAIL", "RPBA_CV1_TERMINATION_FAIL", "RPBA_NUMERIC_RV_FAIL"}
        or performance_case.startswith("RPBA_DNO_") else data.repairs_main
    )
    _draw_text_box(c, R["repair_main"], repairs_text, size=8)

    # Gauge / remarks / tester
    _draw_text_box(
        c,
        R["gauge_make_model"],
        data.gauge_make_model,
        size=8,
    )
    _draw_text_box(c, R["gauge_serial"], data.gauge_serial, size=8)
    _draw_text_box(
        c,
        R["gauge_accuracy"],
        data.gauge_accuracy_date,
        size=7.5,
    )

    remarks = data.remarks
    if performance_case == "RPBA_PRESSURE_DIFFERENCE_FAIL" and not remarks.strip():
        differential = _reading(data.first_check, "First Check") - _reading(data.relief_valve, "Relief Valve")
        differential_text = format(differential.normalize(), "f")
        remarks = f"CV1 TO RELIEF VALVE DIFFERENTIAL {differential_text} PSI - BELOW 3 PSI MINIMUM"
    elif performance_case == "RPBA_CV1_CV2_FAIL" and not remarks.strip():
        remarks = "CV1 BELOW 5 PSI MINIMUM; CV2 BELOW 1 PSI MINIMUM"
    elif performance_case == "RPBA_CV1_TERMINATION_FAIL" and not remarks.strip():
        remarks = "CV1 BELOW 5 PSI MINIMUM"
    elif performance_case == "DCVA_CV1_FAIL" and not remarks.strip():
        remarks = "CV1 BELOW 1 PSI MINIMUM"
    elif performance_case == "DCVA_CV1_CV2_FAIL" and not remarks.strip():
        remarks = "CV1 AND CV2 BELOW 1 PSI MINIMUM"
    elif performance_case == "RPBA_NUMERIC_RV_CV2_FAIL" and not remarks.strip():
        remarks = "CV2 BELOW 1 PSI MINIMUM; RELIEF VALVE BELOW 2 PSI MINIMUM"
    elif performance_case == "RPBA_NUMERIC_RV_FAIL" and not remarks.strip():
        remarks = "RELIEF VALVE BELOW 2 PSI MINIMUM"
    _draw_multiline_remarks(c, remarks)

    _draw_text_box(c, R["company_name"], data.company_name, size=7.5)
    _draw_multiline_text_box(
        c,
        R["company_address"],
        data.company_address,
        size=7,
    )
    _draw_text_box(c, R["company_phone"], data.company_phone, size=8)

    _draw_text_box(c, R["tester_print"], data.tester_name, size=8)
    _draw_text_box(
        c,
        R["tester_signature"],
        data.tester_signature or data.tester_name,
        size=8,
    )
    _draw_text_box(c, R["tester_license"], data.tester_license, size=8)
    _draw_text_box(
        c,
        R["tester_expiration"],
        data.tester_license_expiration,
        size=8,
    )

    # Checkboxes
    _draw_check(c, C["rpba" if assembly == "RPBA" else "dcva"])

    reason_check = {
        "ANNUAL": "reason_existing",
        "NEW INSTALL": "reason_new",
        "REPLACEMENT": "reason_replacement",
    }[reason]
    _draw_check(c, C[reason_check])

    _draw_check(
        c,
        C["code_yes" if data.code_compliant else "code_no"],
    )
    _draw_check(
        c,
        C["aux_yes" if data.auxiliary_supply else "aux_no"],
    )

    if performance_case != "UATT":
        _draw_check(c, C["pass" if performance_case == "PASS" else "fail"])
        _draw_check(c, C[
            "initial_first_leaked" if performance_case in {"RPBA_CV1_CV2_FAIL", "DCVA_CV1_CV2_FAIL", "DCVA_CV1_FAIL", "RPBA_CV1_TERMINATION_FAIL"}
            else "initial_first_closed"
        ])
        _draw_check(c, C[
            "initial_second_closed" if performance_case in {"RPBA_PRESSURE_DIFFERENCE_FAIL", "PASS", "DCVA_CV1_FAIL", "RPBA_DNO_CV2_PASS", "RPBA_CV1_TERMINATION_FAIL", "RPBA_NUMERIC_RV_FAIL"}
            else "initial_second_leaked"
        ])
        if performance_case.startswith("RPBA_DNO_"):
            _draw_check(c, C["initial_relief_dno"])

    _draw_check(
        c,
        C[
            "gauge_potable"
            if gauge_use == "POTABLE"
            else "gauge_non_potable"
        ],
    )

    c.save()
    buffer.seek(0)

    blank_reader = PdfReader(blank_path)

    if len(blank_reader.pages) != 1:
        raise TwuPdfError(
            "TWU Blank Master must contain exactly one page."
        )

    overlay_reader = PdfReader(buffer)

    page = blank_reader.pages[0]
    page.merge_page(
        overlay_reader.pages[0]
    )

    if "/Annots" in page:
        del page["/Annots"]

    writer = PdfWriter()
    writer.add_page(page)

    with output_path.open("wb") as f:
        writer.write(f)

    verify = PdfReader(output_path)

    if len(verify.pages) != 1:
        raise TwuPdfError(
            "Rendered TWU report has unexpected page count."
        )

    if verify.pages[0].get("/Annots"):
        raise TwuPdfError(
            "Rendered TWU report still contains annotations."
        )

    if "/AcroForm" in verify.trailer["/Root"]:
        raise TwuPdfError(
            "Rendered TWU report still contains an AcroForm."
        )

    return output_path
