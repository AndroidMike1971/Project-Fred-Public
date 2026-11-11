"""Conway Corp PDF rendering for Project Fred."""

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from io import BytesIO
from pathlib import Path

from pypdf import PdfReader, PdfWriter
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfgen import canvas
from project_fred.validation import (
    RPZA_BRANCH_NOT_APPLICABLE,
    RPZA_BRANCH_REASON_CV1_FAILED,
    has_conway_failure_remark,
    zero_floor_decimal,
    zero_floor_text,
)


class ConwayPdfError(ValueError):
    """Raised when a Conway Corp report cannot be rendered safely."""


@dataclass
class ConwayReportData:
    # Inspection / customer
    date_of_test: str
    test_time: str
    customer_name: str
    service_address: str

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

    # Conway application classification.
    # Must be supplied explicitly until adapter mapping is approved.
    application_type: str = ""

    # Technician / gauge
    tester_name: str = ""
    signature_name: str = ""
    tester_phone: str = ""
    att_number: str = ""
    gauge_calibration_date: str = ""

    # Optional customer / account information
    account_number: str = ""
    meter_number: str = ""
    customer_phone: str = ""

    # Optional pressure information
    supply_pressure: str | None = None
    discharge_pressure: str | None = None

    # Conway installation / site options
    flood_protection: bool | None = None
    new_installation: bool | None = None

    installation_company: str = ""
    installer_name: str = ""
    date_installed: str = ""

    remarks: str = ""

    passed: bool = True
    rpza_branch_state: str | None = None
    rpza_branch_reason: str | None = None


# --------------------------------------------------
# Approved Conway Corp rectangles
# Visual mapping approved from proof v0.3.
# --------------------------------------------------

R = {
    "customer": [37.68, 684.36, 241.8, 713.16],
    "account": [244.32, 684.36, 399.24, 713.16],
    "meter": [401.76, 684.36, 574.44, 713.16],

    "address": [37.68, 643.92, 241.8, 672.72],
    "customer_phone": [244.32, 643.92, 372.24, 672.72],
    "date": [374.701, 644.288, 476.59, 674.495],
    "time": [477.586, 644.952, 573.833, 673.831],

    "height": [70.68, 609.96, 123.96, 627.48],
    "make": [190.32, 603.36, 313.8, 632.16],
    "model": [316.32, 603.36, 417.24, 632.16],
    "size": [419.76, 603.36, 475.8, 632.16],
    "serial": [478.32, 603.36, 574.44, 632.16],

    "supply": [264.96, 519.48, 313.8, 537.0],
    "discharge": [372.96, 519.48, 417.36, 537.0],

    "rpza_cv1": [146.88, 460.92, 177.96, 478.44],
    "rpza_rv": [146.88, 433.32, 177.96, 450.84],
    "rpza_buffer": [146.88, 405.72, 177.96, 423.24],
    "rpza_cv2": [146.88, 341.28, 177.96, 358.8],

    "dcva_cv1": [430.44, 461.04, 461.52, 478.32],
    "dcva_cv2": [430.44, 395.64, 461.52, 413.16],

    "other_application": [488.28, 311.76, 532.68, 329.16],

    "installation_company": [37.68, 256.92, 223.8, 285.72],
    "installer": [226.32, 256.92, 381.24, 285.72],
    "date_installed": [482.76, 256.92, 574.44, 285.72],

    "remarks": [37.68, 212.28, 318.24, 241.08],
    "location": [320.76, 212.28, 574.44, 241.08],

    # Approved v0.3 bottom-block shift.
    "tester_printed": [55.68, 131.28, 205.44, 160.08],
    "signature": [227.523, 132.573, 398.808, 159.195],
    "tester_phone": [420.484, 131.802, 575.979, 159.58],

    "att": [55.32, 88.08, 205.8, 116.88],
    "calibration": [450.141, 95.213, 553.255, 116.828],
}


C = {
    "freeze_yes": [45.678, 573.185, 60.078, 587.585],
    "freeze_no": [123.634, 572.41, 138.168, 586.81],

    "flood_yes": [167.386, 572.025, 181.786, 586.425],
    "flood_no": [206.057, 571.254, 220.457, 585.654],

    "inside": [262.289, 562.47, 276.689, 576.87],
    "hot_box": [314.67, 562.085, 329.07, 576.485],
    "heat_tape": [367.821, 561.737, 382.221, 576.137],
    "none": [412.113, 562.7, 426.513, 577.1],
    "freeze_other": [452.169, 562.7, 466.569, 577.1],

    "strainer_yes": [485.677, 568.329, 500.077, 582.729],
    "strainer_no": [532.666, 568.329, 547.066, 582.729],

    "rpza": [55.462, 522.029, 69.862, 536.429],
    "dcva": [107.843, 521.874, 122.243, 536.274],
    "drpza": [158.683, 521.488, 173.083, 535.888],
    "ddcva": [211.064, 521.874, 225.464, 536.274],

    "air_gap_yes": [473.427, 521.725, 487.827, 536.125],
    "air_gap_no": [521.185, 521.725, 535.585, 536.125],

    "rpza_pass_1": [274.999, 455.864, 292.999, 473.864],
    "rpza_pass_2": [274.999, 426.978, 292.999, 444.978],
    "rpza_pass_3": [275.384, 401.943, 293.384, 419.943],
    "rpza_pass_4": [275.384, 381.53, 293.384, 399.53],
    "rpza_pass_5": [275.384, 363.042, 293.384, 381.042],
    "rpza_pass_6": [275.384, 334.541, 293.384, 352.541],

    "dcva_pass_1": [535.747, 457.405, 553.747, 475.405],
    "dcva_pass_2": [536.132, 438.532, 554.132, 456.532],
    "dcva_pass_3": [536.132, 420.045, 554.132, 438.045],
    "dcva_pass_4": [536.132, 392.699, 554.132, 410.699],

    "commercial": [405.566, 343.4, 423.566, 361.4],
    "industrial": [405.951, 324.527, 423.951, 342.527],
    "irrigation": [405.951, 306.425, 423.951, 324.425],

    "fire": [536.517, 343.4, 554.517, 361.4],
    "residential": [536.903, 325.297, 554.903, 343.297],
    "application_other": [537.288, 307.195, 555.288, 325.195],

    "new_yes": [412.883, 263.288, 430.883, 281.288],
    "new_no": [455.25, 262.903, 473.25, 280.903],
}


# --------------------------------------------------
# Drawing helpers
# --------------------------------------------------

def _draw_text_box(c, rect, value, size=9, xpad=4):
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


def _draw_bounded_text(c, rect, value, size=9, xpad=4):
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
        raise ConwayPdfError(
            "Conway text is too long for the approved field: "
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
    """Approved Conway v0.3 check geometry."""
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


# --------------------------------------------------
# Formatting / rules
# --------------------------------------------------

def _strip_height_inches(value: str) -> str:
    value = value.strip()

    if value.endswith('"'):
        value = value[:-1]

    return value


def _buffer(cv1: str, rv: str) -> str:
    try:
        result = _decimal_reading(cv1, "CV1") - _decimal_reading(rv, "RV")
    except Exception as exc:
        raise ConwayPdfError(
            "Unable to calculate Conway RPZA buffer from "
            f"CV1={cv1!r}, RV={rv!r}"
        ) from exc

    return f"{result:.1f}"


def _decimal_reading(value: str, label: str) -> Decimal:
    try:
        return zero_floor_decimal(Decimal(value))
    except Exception as exc:
        raise ConwayPdfError(
            f"Unable to interpret Conway {label} reading: {value!r}"
        ) from exc


def _display_reading(value: str, label: str) -> str:
    return zero_floor_text(value, _decimal_reading(value, label))


def select_conway_failure_case(
    assembly_type, cv1, cv2, rv,
    rpza_branch_state=None, rpza_branch_reason=None,
) -> str | None:
    """Only the seven human-reviewed Conway isolated failure patterns."""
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
    if kind != "R":
        return None
    if first < Decimal("5.0"):
        if (not rv_source and second >= Decimal("1.0")
                and rpza_branch_state == RPZA_BRANCH_NOT_APPLICABLE
                and rpza_branch_reason == RPZA_BRANCH_REASON_CV1_FAILED):
            return "RPZA_CV1"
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


CONWAY_FAILURE_PASS_CHECKS = {
    "DCVA_CV1": ("dcva_pass_2", "dcva_pass_3", "dcva_pass_4"),
    "DCVA_CV2": ("dcva_pass_1",),
    "RPZA_CV1": ("rpza_pass_4", "rpza_pass_5", "rpza_pass_6"),
    "RPZA_BUFFER": ("rpza_pass_1", "rpza_pass_2", "rpza_pass_4", "rpza_pass_5", "rpza_pass_6"),
    "RPZA_CV2": ("rpza_pass_1", "rpza_pass_2", "rpza_pass_3"),
    "RPZA_RV": ("rpza_pass_1", "rpza_pass_3", "rpza_pass_4", "rpza_pass_5", "rpza_pass_6"),
    "RPZA_DNO": ("rpza_pass_1", "rpza_pass_4", "rpza_pass_5", "rpza_pass_6"),
}


def _validate(data: ConwayReportData):
    service = data.service_type.strip().upper()
    assembly = data.assembly_type.strip().upper()
    freeze = data.freeze_protection.strip().upper()
    application = data.application_type.strip().lower()

    if service not in {"D", "F", "I"}:
        raise ConwayPdfError(
            f"Unsupported Conway service type: {data.service_type!r}"
        )

    if assembly not in {"D", "R"}:
        raise ConwayPdfError(
            f"Unsupported Conway assembly type: {data.assembly_type!r}"
        )

    # Only mappings positively established by the approved Conway proofs
    # or explicit form labels are accepted here. OE remains intentionally
    # unmapped until Project Fred adopts a Conway-specific conversion.
    if freeze not in {"IB", "HB", "HT", "N", "OTHER"}:
        raise ConwayPdfError(
            "Unsupported or unmapped Conway freeze protection: "
            f"{data.freeze_protection!r}"
        )

    if application not in {
        "commercial",
        "industrial",
        "irrigation",
        "fire",
        "residential",
        "other",
    }:
        raise ConwayPdfError(
            "Conway application type must be explicitly supplied as "
            "commercial, industrial, irrigation, fire, residential, "
            f"or other; got {data.application_type!r}"
        )

    failure_case = None
    if not data.passed:
        failure_case = select_conway_failure_case(
            data.assembly_type, data.cv1, data.cv2, data.rv,
            data.rpza_branch_state, data.rpza_branch_reason,
        )
        if failure_case is None:
            raise ConwayPdfError("Conway failure is not an approved isolated case.")
        if not has_conway_failure_remark(data.remarks):
            raise ConwayPdfError("Conway FAIL requires a supplied failure remark.")
        if data.flood_protection is False:
            raise ConwayPdfError("Approved Conway FAIL reports require Flooding Yes; explicit No conflicts.")

    if assembly == "R" and not data.rv and failure_case != "RPZA_CV1":
        raise ConwayPdfError(
            "Conway RPZA report requires an RV reading."
        )

    return failure_case


# --------------------------------------------------
# Main renderer
# --------------------------------------------------

def render_conway_report(
    blank_path: str | Path,
    output_path: str | Path,
    data: ConwayReportData,
):
    """Render one flattened Conway Corp report."""

    failure_case = _validate(data)

    blank_path = Path(blank_path)
    output_path = Path(output_path)

    if not blank_path.exists():
        raise ConwayPdfError(
            f"Conway Blank Master not found: {blank_path}"
        )

    output_path.parent.mkdir(
        parents=True,
        exist_ok=True,
    )

    assembly = data.assembly_type.strip().upper()
    freeze = data.freeze_protection.strip().upper()
    application = data.application_type.strip().lower()

    # --------------------------------------------------
    # Overlay
    # --------------------------------------------------

    buffer = BytesIO()
    c = canvas.Canvas(
        buffer,
        pagesize=(612, 792),
    )

    # Customer / inspection
    _draw_bounded_text(c, R["customer"], data.customer_name, size=10)
    _draw_bounded_text(c, R["account"], data.account_number, size=9)
    _draw_bounded_text(c, R["meter"], data.meter_number, size=9)
    _draw_bounded_text(c, R["address"], data.service_address, size=8)
    _draw_bounded_text(c, R["customer_phone"], data.customer_phone, size=9)
    _draw_text_box(c, R["date"], data.date_of_test, size=10)
    _draw_text_box(c, R["time"], data.test_time, size=10)

    # Assembly
    _draw_text_box(c, R["height"], _strip_height_inches(data.height), size=10)
    _draw_bounded_text(c, R["make"], data.manufacturer, size=10)
    _draw_bounded_text(c, R["model"], data.model, size=9)
    _draw_text_box(c, R["size"], data.size, size=10)
    _draw_bounded_text(c, R["serial"], data.serial_number, size=10)
    _draw_text_box(c, R["supply"], data.supply_pressure, size=9)
    _draw_text_box(c, R["discharge"], data.discharge_pressure, size=9)

    # Assembly location / installation information
    _draw_bounded_text(c, R["location"], data.assembly_location, size=10)
    _draw_bounded_text(c, R["installation_company"], data.installation_company, size=8.5)
    _draw_bounded_text(c, R["installer"], data.installer_name, size=8.5)
    _draw_text_box(c, R["date_installed"], data.date_installed, size=9)
    _draw_bounded_text(c, R["remarks"], data.remarks, size=9)

    # Technician / gauge
    _draw_bounded_text(c, R["tester_printed"], data.tester_name, size=9)
    _draw_bounded_text(c, R["signature"], data.signature_name or data.tester_name, size=9)
    _draw_bounded_text(c, R["tester_phone"], data.tester_phone, size=9)
    _draw_text_box(c, R["att"], data.att_number, size=10)
    _draw_text_box(c, R["calibration"], data.gauge_calibration_date, size=9)

    # --------------------------------------------------
    # Freeze / flood protection
    # --------------------------------------------------

    if freeze == "N":
        _draw_check(c, C["freeze_no"])
    else:
        _draw_check(c, C["freeze_yes"])

    freeze_check = {
        "IB": "inside",
        "HB": "hot_box",
        "HT": "heat_tape",
        "N": "none",
        "OTHER": "freeze_other",
    }[freeze]

    _draw_check(c, C[freeze_check])

    if data.flood_protection is True or (failure_case and data.flood_protection is None):
        _draw_check(c, C["flood_yes"])
    elif data.flood_protection is False:
        _draw_check(c, C["flood_no"])

    # --------------------------------------------------
    # Assembly type / Air Gap / Y-Strainer
    # Adopted Conway rule:
    # RPZA = YES air gap + YES strainer
    # DCVA = NO air gap + NO strainer
    # --------------------------------------------------

    if assembly == "D":
        _draw_check(c, C["dcva"])
        _draw_check(c, C["air_gap_no"])
        _draw_check(c, C["strainer_no"])

        _draw_text_box(c, R["dcva_cv1"], _display_reading(data.cv1, "CV1"), size=10)
        _draw_text_box(c, R["dcva_cv2"], _display_reading(data.cv2, "CV2"), size=10)

        for name in (
            "dcva_pass_1",
            "dcva_pass_2",
            "dcva_pass_3",
            "dcva_pass_4",
        ):
            if failure_case and name not in CONWAY_FAILURE_PASS_CHECKS[failure_case]:
                continue
            _draw_check(c, C[name])

    else:
        _draw_check(c, C["rpza"])
        _draw_check(c, C["air_gap_yes"])
        _draw_check(c, C["strainer_yes"])

        _draw_text_box(c, R["rpza_cv1"], _display_reading(data.cv1, "CV1"), size=10)
        if failure_case not in {"RPZA_CV1", "RPZA_DNO"}:
            _draw_text_box(c, R["rpza_rv"], _display_reading(data.rv, "RV"), size=10)
            _draw_text_box(c, R["rpza_buffer"], _buffer(data.cv1, data.rv), size=10)
        _draw_text_box(c, R["rpza_cv2"], _display_reading(data.cv2, "CV2"), size=10)

        for name in (
            "rpza_pass_1",
            "rpza_pass_2",
            "rpza_pass_3",
            "rpza_pass_4",
            "rpza_pass_5",
            "rpza_pass_6",
        ):
            if failure_case and name not in CONWAY_FAILURE_PASS_CHECKS[failure_case]:
                continue
            _draw_check(c, C[name])

    # --------------------------------------------------
    # Application
    # --------------------------------------------------

    application_check = {
        "commercial": "commercial",
        "industrial": "industrial",
        "irrigation": "irrigation",
        "fire": "fire",
        "residential": "residential",
        "other": "application_other",
    }[application]

    _draw_check(c, C[application_check])

    # --------------------------------------------------
    # New installation
    # --------------------------------------------------

    if data.new_installation is True:
        _draw_check(c, C["new_yes"])
    elif data.new_installation is False:
        _draw_check(c, C["new_no"])

    c.save()
    buffer.seek(0)

    # --------------------------------------------------
    # Merge and flatten
    # --------------------------------------------------

    blank_reader = PdfReader(blank_path)

    if len(blank_reader.pages) != 1:
        raise ConwayPdfError(
            "Conway Blank Master must contain exactly one page."
        )

    overlay_reader = PdfReader(buffer)

    page = blank_reader.pages[0]
    page.merge_page(overlay_reader.pages[0])

    if "/Annots" in page:
        del page["/Annots"]

    writer = PdfWriter()
    writer.add_page(page)

    with output_path.open("wb") as f:
        writer.write(f)

    # Structural verification
    verify = PdfReader(output_path)

    if len(verify.pages) != 1:
        raise ConwayPdfError(
            "Rendered Conway report has unexpected page count."
        )

    if verify.pages[0].get("/Annots"):
        raise ConwayPdfError(
            "Rendered Conway report still contains annotations."
        )

    if "/AcroForm" in verify.trailer["/Root"]:
        raise ConwayPdfError(
            "Rendered Conway report still contains an AcroForm."
        )

    return output_path
