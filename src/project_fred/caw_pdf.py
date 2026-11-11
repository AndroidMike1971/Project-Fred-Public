"""Central Arkansas Water PDF rendering for Project Fred."""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from io import BytesIO
from pathlib import Path

from pypdf import PdfReader, PdfWriter
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfgen import canvas

from project_fred.validation import (
    CAW_RPZA_CV1_FAIL_REMARK,
    RPZA_BRANCH_NOT_APPLICABLE,
    RPZA_BRANCH_REASON_CV1_FAILED,
    zero_floor_decimal,
    zero_floor_text,
)


class CawPdfError(ValueError):
    """Raised when a CAW report cannot be rendered safely."""


@dataclass
class CawReportData:
    # Inspection / customer
    date_of_test: str
    test_time: str
    customer_name: str
    service_address: str
    business_type: str

    # Assembly
    service_type: str          # D / F / I
    assembly_type: str         # D = DCVA / R = RPZA
    size: str
    manufacturer: str
    model: str
    serial_number: str
    assembly_location: str
    height: str
    freeze_protection: str

    # Test readings
    cv1: str
    cv2: str
    rv: str | None = None

    # Technician / company / gauge
    tester_name: str = ""
    att_number: str = ""
    company_name: str = ""
    tester_phone: str = ""
    gauge_serial: str = ""
    gauge_calibration_date: str = ""

    # Optional CAW identifiers
    account_number: str = ""
    meter_number: str = ""

    # Installation classification
    installation_type: str = "Containment"

    # Optional pressure information
    supply_pressure: str | None = None
    discharge_pressure: str | None = None

    # Service line defaults to assembly size when omitted
    service_line_size: str | None = None

    # Optional CAW confirmation number
    confirmation_number: str = ""

    # RPZA Y-strainer override.
    # None = use normal CAW default:
    # RPZA True, DCVA False.
    y_strainer_installed: bool | None = None

    # Blow-off default is False.
    blowoff_installed: bool = False

    # New installation / replacement information
    installation_status: str = "existing"   # existing/new/replacement
    date_installed: str = ""
    installation_company: str = ""
    installation_company_phone: str = ""

    remarks: str = ""

    passed: bool = True
    rpza_branch_state: str | None = None
    rpza_branch_reason: str | None = None


# --------------------------------------------------
# Approved CAW rectangles
# --------------------------------------------------

R = {
    "confirmation": [429.25, 718.39, 593.15, 732.39],

    "customer": [37.015, 643.74, 241.975, 665.099],
    "account": [258.141, 642.996, 438.719, 665.471],
    "meter": [441.491, 642.996, 589.125, 664.727],

    "address": [31.063, 607.513, 246.44, 626.268],
    "date": [442.738, 607.775, 516.085, 630.679],
    "time": [518.052, 607.141, 589.498, 630.36],

    "height": [96.18, 579.049, 122.043, 595.841],

    "make": [141.925, 577.491, 257.188, 592.257],
    "model": [257.188, 577.902, 363.836, 595.128],
    "assembly_size": [367.118, 579.132, 436.85, 594.718],
    "serial": [443.272, 577.37, 586.521, 595.381],

    "supply_pressure": [30.032, 543.449, 112.831, 557.273],
    "discharge_pressure": [150.944, 543.449, 224.07, 557.273],
    "service_line_size": [268.673, 545.5, 342.917, 562.316],

    # RPZA
    "rpza_cv1": [92.294, 476.415, 175.093, 490.239],
    "rpza_rv": [92.543, 454.906, 176.088, 468.73],
    "rpza_buffer": [92.192, 432.595, 176.481, 446.42],
    "rpza_cv2": [87.006, 366.427, 180.222, 380.252],

    # DCVA
    "dcva_cv1": [384.757, 476.081, 450.442, 489.906],
    "dcva_cv2": [384.404, 411.032, 454.554, 424.856],

    "business_type": [316.604, 357.41, 587.889, 386.851],
    "assembly_location": [316.008, 316.51, 531.115, 345.951],

    "installation_company": [24.186, 258.076, 254.919, 274.495],
    "installation_phone": [258.16, 258.659, 398.859, 275.078],
    "date_installed": [510.931, 259.591, 584.349, 274.517],

    "remarks": [71.059, 233.521, 587.145, 257.753],

    "att": [23.066, 176.343, 88.242, 199.087],
    "company": [100.458, 177.343, 250.457, 199.343],
    "tester_phone": [433.796, 177.715, 583.796, 199.715],

    "gauge_serial": [425.612, 140.14, 501.948, 159.163],
    "calibration_date": [510.561, 140.537, 583.98, 156.579],
}


C = {
    "containment": [268.809, 612.535, 278.107, 621.832],
    "isolation": [368.605, 612.539, 377.903, 621.836],

    "air_gap_yes": [369.289, 543.316, 378.587, 552.613],
    "air_gap_no": [409.762, 542.901, 419.06, 552.198],

    "strainer_yes": [445.742, 543.688, 455.04, 552.985],
    "strainer_no": [484.356, 543.273, 493.654, 552.57],

    "blowoff_yes": [517.176, 555.59, 526.474, 564.887],
    "blowoff_no": [558.394, 555.176, 567.692, 564.473],

    "rpza": [49.563, 519.855, 58.861, 529.153],
    "dcva": [146.955, 519.877, 156.253, 529.174],

    "outdoor_enclosure": [320.884, 513.346, 330.182, 522.643],
    "inside_building": [446.264, 513.343, 455.562, 522.64],
    "none": [540.392, 513.713, 549.69, 523.01],

    # RPZA individual PASS checks
    "rpza_pass_1": [290.266, 476.464, 299.564, 485.761],
    "rpza_pass_2": [290.617, 454.198, 299.914, 463.495],
    "rpza_pass_3": [290.266, 432.257, 299.564, 441.554],
    "rpza_pass_4": [290.287, 410.681, 299.585, 419.978],
    "rpza_pass_5": [289.937, 387.985, 299.234, 397.283],
    "rpza_pass_6": [289.958, 366.417, 299.256, 375.715],

    # DCVA individual PASS checks
    "dcva_pass_1": [564.668, 476.072, 573.966, 485.369],
    "dcva_pass_2": [565.433, 454.866, 574.73, 464.163],
    "dcva_pass_3": [565.082, 432.544, 574.38, 441.842],
    "dcva_pass_4": [565.103, 410.978, 574.401, 420.276],

    "overall_pass": [175.417, 294.959, 184.715, 304.257],
    "overall_fail": [258.012, 294.956, 267.31, 304.254],

    "domestic": [319.401, 290.117, 328.699, 299.415],
    "irrigation": [400.136, 290.115, 409.434, 299.413],
    "fire": [513.237, 290.113, 522.535, 299.411],

    "new_installation": [405.709, 273.38, 415.007, 282.678],
    "replacement": [405.455, 260.729, 414.754, 270.027],
}


# --------------------------------------------------
# Drawing helpers
# --------------------------------------------------

def _draw_text_box(c, rect, value, size=10, xpad=3):
    if value in (None, ""):
        return

    x1, y1, x2, y2 = rect
    height = y2 - y1

    c.setFont("Helvetica", size)
    c.drawString(
        x1 + xpad,
        y1 + ((height - size) / 2) + 2,
        str(value),
    )


def _draw_centered(c, rect, value, size=10):
    if value in (None, ""):
        return

    x1, y1, x2, y2 = rect
    height = y2 - y1

    c.setFont("Helvetica", size)
    c.drawCentredString(
        (x1 + x2) / 2,
        y1 + ((height - size) / 2) + 2,
        str(value),
    )


def _draw_bounded_text(c, rect, value, size=9, xpad=3):
    if value in (None, ""):
        return

    value = str(value)

    x1, y1, x2, y2 = rect
    max_width = (x2 - x1) - (2 * xpad)

    width = pdfmetrics.stringWidth(
        value,
        "Helvetica",
        size,
    )

    if width > max_width:
        raise CawPdfError(
            "CAW text is too long for the approved field: "
            f"{value!r}"
        )

    _draw_text_box(
        c,
        rect,
        value,
        size=size,
        xpad=xpad,
    )


def _draw_check(c, rect):
    x1, y1, x2, y2 = rect
    width = x2 - x1
    height = y2 - y1

    c.setLineWidth(1.3)
    c.setLineCap(1)

    c.line(
        x1 + 0.20 * width,
        y1 + 0.52 * height,
        x1 + 0.42 * width,
        y1 + 0.28 * height,
    )

    c.line(
        x1 + 0.42 * width,
        y1 + 0.28 * height,
        x1 + 0.82 * width,
        y1 + 0.78 * height,
    )


# --------------------------------------------------
# Formatting / rules
# --------------------------------------------------

def _strip_height_inches(value: str) -> str:
    value = value.strip()

    if value.endswith('"'):
        value = value[:-1]

    return value


def _format_confirmation(value: str) -> str:
    value = value.strip()

    if not value:
        return ""

    if "CONF" in value.upper():
        return value

    return f"CONF #{value.lstrip('#').strip()}"


def _buffer(cv1: str, rv: str) -> str:
    try:
        result = _decimal_reading(cv1, "CV1") - _decimal_reading(rv, "RV")
    except Exception as exc:
        raise CawPdfError(
            f"Unable to calculate CAW RPZA buffer from "
            f"CV1={cv1!r}, RV={rv!r}"
        ) from exc

    return f"{result:.1f}"


def _decimal_reading(value: str, label: str) -> Decimal:
    try:
        return zero_floor_decimal(Decimal(value))
    except Exception as exc:
        raise CawPdfError(
            f"Unable to interpret CAW {label} reading: {value!r}"
        ) from exc


def _display_reading(value: str, label: str) -> str:
    return zero_floor_text(value, _decimal_reading(value, label))


def is_caw_dcva_cv1_failure(assembly_type, cv1, cv2, rv) -> bool:
    """Identify only the approved DCVA CV1-only hydraulic failure."""
    return select_caw_failure_case(assembly_type, cv1, cv2, rv) == "DCVA_CV1"


def select_caw_failure_case(assembly_type, cv1, cv2, rv) -> str | None:
    """Select only proof-backed isolated failures; RPZA CV1 stays separate."""
    kind = assembly_type.strip().upper()
    rv_source = (rv or "").strip()
    try:
        first = zero_floor_decimal(Decimal(cv1))
        second = zero_floor_decimal(Decimal(cv2))
    except (InvalidOperation, TypeError, ValueError):
        return None
    if not first.is_finite() or not second.is_finite():
        return None

    if kind == "D" and not rv_source:
        if first < Decimal("1.0") and second >= Decimal("1.0"):
            return "DCVA_CV1"
        if first >= Decimal("1.0") and second < Decimal("1.0"):
            return "DCVA_CV2"
        return None

    if kind != "R" or first < Decimal("5.0"):
        return None
    if rv_source.upper() == "DNO":
        return "RPZA_DNO" if second >= Decimal("1.0") else None
    try:
        relief = zero_floor_decimal(Decimal(rv_source))
    except (InvalidOperation, ValueError):
        return None
    if not relief.is_finite():
        return None

    buffer = first - relief
    if relief >= Decimal("2.0") and buffer < Decimal("3.0") and second >= Decimal("1.0"):
        return "RPZA_BUFFER"
    if relief >= Decimal("2.0") and buffer >= Decimal("3.0") and second < Decimal("1.0"):
        return "RPZA_CV2"
    if relief < Decimal("2.0") and buffer >= Decimal("3.0") and second >= Decimal("1.0"):
        return "RPZA_RV"
    return None


CAW_FAILURE_PASS_CHECKS = {
    "DCVA_CV1": ("dcva_pass_2", "dcva_pass_3", "dcva_pass_4"),
    "DCVA_CV2": ("dcva_pass_1",),
    "RPZA_BUFFER": ("rpza_pass_1", "rpza_pass_2", "rpza_pass_4", "rpza_pass_5", "rpza_pass_6"),
    "RPZA_CV2": ("rpza_pass_1", "rpza_pass_2", "rpza_pass_3"),
    "RPZA_RV": ("rpza_pass_1", "rpza_pass_3", "rpza_pass_4", "rpza_pass_5", "rpza_pass_6"),
    "RPZA_DNO": ("rpza_pass_1", "rpza_pass_4", "rpza_pass_5", "rpza_pass_6"),
}


def _is_caw_cv1_failure(data: CawReportData) -> bool:
    return (
        not data.passed
        and data.assembly_type.strip().upper() == "R"
        and data.rpza_branch_state == RPZA_BRANCH_NOT_APPLICABLE
        and data.rpza_branch_reason == RPZA_BRANCH_REASON_CV1_FAILED
    )


def _validate(data: CawReportData):
    service = data.service_type.strip().upper()
    assembly = data.assembly_type.strip().upper()
    installation = data.installation_type.strip().lower()
    freeze = data.freeze_protection.strip().upper()
    status = data.installation_status.strip().lower()

    if service not in {"D", "F", "I"}:
        raise CawPdfError(
            f"Unsupported CAW service type: {data.service_type!r}"
        )

    if assembly not in {"D", "R"}:
        raise CawPdfError(
            f"Unsupported CAW assembly type: {data.assembly_type!r}"
        )

    if installation not in {"containment", "isolation"}:
        raise CawPdfError(
            f"Unsupported CAW installation type: "
            f"{data.installation_type!r}"
        )

    if freeze not in {"IB", "HB", "OE", "N"}:
        raise CawPdfError(
            f"Unsupported CAW freeze protection: "
            f"{data.freeze_protection!r}"
        )

    if status not in {"existing", "new", "replacement"}:
        raise CawPdfError(
            f"Unsupported CAW installation status: "
            f"{data.installation_status!r}"
        )

    caw_cv1_failure = _is_caw_cv1_failure(data)

    if caw_cv1_failure:
        if data.rv not in (None, ""):
            raise CawPdfError(
                "CAW RPZA CV1 failure must render RV blank."
            )

        cv1 = _decimal_reading(data.cv1, "CV1")

        if cv1 >= Decimal("5.0"):
            raise CawPdfError(
                "CAW RPZA CV1-failure state requires CV1 below 5.0 PSI."
            )

        if data.cv2.strip():
            _decimal_reading(data.cv2, "CV2")

        if data.remarks.strip() != CAW_RPZA_CV1_FAIL_REMARK:
            raise CawPdfError(
                "CAW RPZA CV1 failure requires the adopted deterministic "
                "failure remark."
            )

    elif assembly == "R" and not data.rv:
        raise CawPdfError(
            "CAW RPZA report requires an RV reading."
        )

    mapped_failure = (
        not data.passed
        and select_caw_failure_case(
            data.assembly_type, data.cv1, data.cv2, data.rv,
        )
        and bool(data.remarks.strip())
    )

    if not data.passed and not caw_cv1_failure and not mapped_failure:
        raise CawPdfError(
            "CAW FAIL rendering is not yet mapped and approved."
        )


# --------------------------------------------------
# Main renderer
# --------------------------------------------------

def render_caw_report(
    blank_path: str | Path,
    output_path: str | Path,
    data: CawReportData,
):
    """Render one flattened Central Arkansas Water report."""

    _validate(data)

    blank_path = Path(blank_path)
    output_path = Path(output_path)

    if not blank_path.exists():
        raise CawPdfError(
            f"CAW Blank Master not found: {blank_path}"
        )

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    service = data.service_type.strip().upper()
    assembly = data.assembly_type.strip().upper()
    installation = data.installation_type.strip().lower()
    freeze = data.freeze_protection.strip().upper()
    status = data.installation_status.strip().lower()

    service_line_size = (
        data.service_line_size
        if data.service_line_size not in (None, "")
        else data.size
    )

    if data.y_strainer_installed is None:
        y_strainer = assembly == "R"
    else:
        y_strainer = data.y_strainer_installed

    # --------------------------------------------------
    # Overlay
    # --------------------------------------------------

    buffer = BytesIO()
    c = canvas.Canvas(
        buffer,
        pagesize=(612, 792),
    )

    # Confirmation
    _draw_centered(
        c,
        R["confirmation"],
        _format_confirmation(data.confirmation_number),
        size=10,
    )

    # Customer / inspection
    _draw_bounded_text(
        c,
        R["customer"],
        data.customer_name,
        size=11,
    )

    _draw_bounded_text(
        c,
        R["account"],
        data.account_number,
        size=10,
    )

    _draw_bounded_text(
        c,
        R["meter"],
        data.meter_number,
        size=10,
    )

    _draw_bounded_text(
        c,
        R["address"],
        data.service_address,
        size=8.5,
    )

    _draw_text_box(
        c,
        R["date"],
        data.date_of_test,
        size=10,
    )

    _draw_text_box(
        c,
        R["time"],
        data.test_time,
        size=10,
    )

    _draw_text_box(
        c,
        R["height"],
        _strip_height_inches(data.height),
        size=9,
    )

    # Assembly
    _draw_bounded_text(
        c,
        R["make"],
        data.manufacturer,
        size=9,
    )

    _draw_bounded_text(
        c,
        R["model"],
        data.model,
        size=9,
    )

    _draw_text_box(
        c,
        R["assembly_size"],
        data.size,
        size=9,
    )

    _draw_bounded_text(
        c,
        R["serial"],
        data.serial_number,
        size=10,
    )

    _draw_text_box(
        c,
        R["supply_pressure"],
        data.supply_pressure,
        size=9,
    )

    _draw_text_box(
        c,
        R["discharge_pressure"],
        data.discharge_pressure,
        size=9,
    )

    _draw_text_box(
        c,
        R["service_line_size"],
        service_line_size,
        size=9,
    )

    # Business and assembly location
    _draw_centered(
        c,
        R["business_type"],
        data.business_type,
        size=10,
    )

    _draw_centered(
        c,
        R["assembly_location"],
        data.assembly_location,
        size=10,
    )

    # New install / replacement information
    _draw_bounded_text(
        c,
        R["installation_company"],
        data.installation_company,
        size=8.5,
    )

    _draw_bounded_text(
        c,
        R["installation_phone"],
        data.installation_company_phone,
        size=9,
    )

    _draw_text_box(
        c,
        R["date_installed"],
        data.date_installed,
        size=9,
    )

    # Remarks
    _draw_bounded_text(
        c,
        R["remarks"],
        data.remarks,
        size=9,
    )

    # Technician / gauge
    _draw_text_box(
        c,
        R["att"],
        data.att_number,
        size=10,
    )

    _draw_bounded_text(
        c,
        R["company"],
        data.company_name,
        size=9,
    )

    _draw_text_box(
        c,
        R["tester_phone"],
        data.tester_phone,
        size=10,
    )

    _draw_text_box(
        c,
        R["gauge_serial"],
        data.gauge_serial,
        size=10,
    )

    _draw_text_box(
        c,
        R["calibration_date"],
        data.gauge_calibration_date,
        size=9,
    )

    # --------------------------------------------------
    # Cover baked technician name and redraw configured name
    # --------------------------------------------------

    c.setFillColorRGB(1, 1, 1)

    c.rect(
        254,
        177.5,
        176,
        13,
        stroke=0,
        fill=1,
    )

    c.setFillColorRGB(0, 0, 0)

    c.setFont("Helvetica", 10)

    c.drawCentredString(
        342,
        181,
        data.tester_name,
    )

    # --------------------------------------------------
    # Installation type
    # --------------------------------------------------

    if installation == "containment":
        _draw_check(c, C["containment"])
    else:
        _draw_check(c, C["isolation"])

    # --------------------------------------------------
    # Air gap / strainer / blow-off
    # --------------------------------------------------

    if assembly == "R":
        _draw_check(c, C["air_gap_yes"])
    else:
        _draw_check(c, C["air_gap_no"])

    if y_strainer:
        _draw_check(c, C["strainer_yes"])
    else:
        _draw_check(c, C["strainer_no"])

    if data.blowoff_installed:
        _draw_check(c, C["blowoff_yes"])
    else:
        _draw_check(c, C["blowoff_no"])

    # --------------------------------------------------
    # Freeze protection
    # --------------------------------------------------

    freeze_check = {
        "IB": "inside_building",
        "HB": "outdoor_enclosure",
        "OE": "outdoor_enclosure",
        "N": "none",
    }[freeze]

    _draw_check(
        c,
        C[freeze_check],
    )

    # --------------------------------------------------
    # Service/application
    # --------------------------------------------------

    application_check = {
        "D": "domestic",
        "I": "irrigation",
        "F": "fire",
    }[service]

    _draw_check(
        c,
        C[application_check],
    )

    # --------------------------------------------------
    # Assembly test section
    # --------------------------------------------------

    failure_case = (
        select_caw_failure_case(data.assembly_type, data.cv1, data.cv2, data.rv)
        if not data.passed and not _is_caw_cv1_failure(data)
        else None
    )

    if assembly == "D":
        _draw_check(c, C["dcva"])

        _draw_text_box(
            c,
            R["dcva_cv1"],
            _display_reading(data.cv1, "CV1"),
            size=10,
        )

        _draw_text_box(
            c,
            R["dcva_cv2"],
            _display_reading(data.cv2, "CV2"),
            size=10,
        )

        for name in (
            "dcva_pass_1",
            "dcva_pass_2",
            "dcva_pass_3",
            "dcva_pass_4",
        ):
            if failure_case and name not in CAW_FAILURE_PASS_CHECKS[failure_case]:
                continue
            _draw_check(c, C[name])

    else:
        _draw_check(c, C["rpza"])

        caw_cv1_failure = _is_caw_cv1_failure(data)

        _draw_text_box(
            c,
            R["rpza_cv1"],
            _display_reading(data.cv1, "CV1"),
            size=10,
        )

        if caw_cv1_failure:
            # Adopted CAW rule: CV1 failure terminates the RV/Buffer
            # branch. Both fields render blank and their PASS boxes
            # remain unchecked.
            if data.cv2.strip():
                cv2 = _decimal_reading(data.cv2, "CV2")

                _draw_text_box(
                    c,
                    R["rpza_cv2"],
                    _display_reading(data.cv2, "CV2"),
                    size=10,
                )

                if cv2 >= Decimal("1.0"):
                    for name in (
                        "rpza_pass_4",
                        "rpza_pass_5",
                        "rpza_pass_6",
                    ):
                        _draw_check(c, C[name])

        else:
            if failure_case != "RPZA_DNO":
                _draw_text_box(
                    c,
                    R["rpza_rv"],
                    _display_reading(data.rv, "RV"),
                    size=10,
                )

                _draw_text_box(
                    c,
                    R["rpza_buffer"],
                    _buffer(data.cv1, data.rv),
                    size=10,
                )

            _draw_text_box(
                c,
                R["rpza_cv2"],
                _display_reading(data.cv2, "CV2"),
                size=10,
            )

            for name in (
                "rpza_pass_1",
                "rpza_pass_2",
                "rpza_pass_3",
                "rpza_pass_4",
                "rpza_pass_5",
                "rpza_pass_6",
            ):
                if failure_case and name not in CAW_FAILURE_PASS_CHECKS[failure_case]:
                    continue
                _draw_check(c, C[name])

    # Overall result
    _draw_check(
        c,
        C["overall_pass" if data.passed else "overall_fail"],
    )

    # --------------------------------------------------
    # New / replacement
    # --------------------------------------------------

    if status == "new":
        _draw_check(
            c,
            C["new_installation"],
        )

    elif status == "replacement":
        _draw_check(
            c,
            C["replacement"],
        )

    c.save()
    buffer.seek(0)

    # --------------------------------------------------
    # Merge and flatten
    # --------------------------------------------------

    blank_reader = PdfReader(blank_path)

    if len(blank_reader.pages) != 1:
        raise CawPdfError(
            "CAW Blank Master must contain exactly one page."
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

    # Structural verification
    verify = PdfReader(output_path)

    if len(verify.pages) != 1:
        raise CawPdfError(
            "Rendered CAW report has unexpected page count."
        )

    if verify.pages[0].get("/Annots"):
        raise CawPdfError(
            "Rendered CAW report still contains annotations."
        )

    if "/AcroForm" in verify.trailer["/Root"]:
        raise CawPdfError(
            "Rendered CAW report still contains an AcroForm."
        )

    return output_path
