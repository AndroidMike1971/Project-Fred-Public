from dataclasses import dataclass
from decimal import Decimal
from io import BytesIO
from pathlib import Path

from pypdf import PdfReader, PdfWriter
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfgen import canvas

from project_fred.validation import zero_floor_decimal, zero_floor_text


class GenericPdfError(Exception):
    """Raised when a Generic report cannot be rendered safely."""


@dataclass
class GenericReportData:
    date_of_test: str

    customer_name: str
    street: str
    city: str
    state: str
    postal_code: str

    service_type: str          # D / F / I
    assembly_type: str         # D = DCVA / R = RPZA

    size: str
    manufacturer: str
    model: str
    serial_number: str
    assembly_location: str

    cv1: str
    cv2: str
    rv: str | None = None

    gauge_make: str = ""
    gauge_model: str = ""
    gauge_serial: str = ""
    gauge_calibration_date: str = ""

    tester_name: str = ""
    att_number: str = ""
    rt_number: str = ""
    telephone: str = ""

    signature_date: str = ""
    tester_signature: str | None = None

    installation_type: str = "Containment"
    supply_pressure: str | None = None
    remarks: str = ""

    passed: bool = True


# --------------------------------------------------
# Approved Generic visual style
# --------------------------------------------------

BODY_SIZE = 12.5
READING_SIZE = 10
CAL_DATE_SIZE = 11
SIGNATURE_SIZE = 14
REMARKS_SIZE = 10


# Checkbox rectangles from approved Generic Blank Master

CHECKS = {
    "Containment": [467.4, 717.12, 478.08, 727.8],
    "Isolation": [467.4, 698.64, 478.08, 709.32],

    "Domestic": [129.24, 642.24, 139.92, 652.92],
    "Irrigation": [283.68, 642.24, 294.36, 652.92],
    "Fire Protection": [438.12, 642.24, 448.8, 652.92],

    "RPZA": [121.56, 623.52, 132.24, 634.2],
    "DCVA": [184.8, 623.52, 195.48, 634.2],

    # DCVA test boxes
    "DCVA_CV1_Leaked": [230.64, 494.28, 241.32, 504.96],
    "DCVA_CV1_Closed": [230.64, 475.56, 241.32, 486.24],
    "DCVA_CV2_Leaked": [230.64, 434.76, 241.32, 445.44],
    "DCVA_CV2_Closed": [230.64, 416.04, 241.32, 426.72],

    # RPZA test boxes
    "RPZA_CV1_Leaked": [51.72, 494.28, 62.4, 504.96],
    "RPZA_CV1_Closed": [51.72, 475.56, 62.4, 486.24],
    "RPZA_RV_DidNotOpen": [51.72, 416.04, 62.4, 426.72],
    "RPZA_CV2_Leaked": [51.72, 374.52, 62.4, 385.2],
    "RPZA_CV2_Closed": [51.72, 355.92, 62.4, 366.6],
    "RPZA_Outlet_Leaked": [51.72, 236.16, 62.4, 246.84],
    "RPZA_Outlet_Closed": [51.72, 217.44, 62.4, 228.12],

    "Passed": [35.76, 157.32, 46.44, 168],
    "Failed": [35.76, 139.08, 46.44, 149.76],
}


def _draw_text(c, x, y, value, size=BODY_SIZE):
    if value in (None, ""):
        return

    c.setFont("Helvetica", size)
    c.drawString(x, y, str(value))


def _draw_bounded_text(
    c,
    x,
    y,
    value,
    max_width,
    size=REMARKS_SIZE,
):
    """Draw one line of text only when it safely fits."""

    if value in (None, ""):
        return

    value = str(value)

    width = pdfmetrics.stringWidth(
        value,
        "Helvetica",
        size,
    )

    if width > max_width:
        raise GenericPdfError(
            "Generic Remarks text is too long for the "
            f"approved single-line field: {value!r}"
        )

    c.setFont("Helvetica", size)
    c.drawString(x, y, value)


def _draw_check(c, rect):
    x1, y1, x2, y2 = rect

    width = x2 - x1
    height = y2 - y1

    c.setLineWidth(1.5)
    c.setLineCap(1)

    c.line(
        x1 + (0.20 * width),
        y1 + (0.52 * height),
        x1 + (0.42 * width),
        y1 + (0.28 * height),
    )

    c.line(
        x1 + (0.42 * width),
        y1 + (0.28 * height),
        x1 + (0.82 * width),
        y1 + (0.78 * height),
    )


def _format_size(value: str) -> str:
    value = value.strip()

    if value.endswith('"'):
        return value[:-1] + " in"

    return value


def _decimal_reading(value: str, label: str) -> Decimal:
    try:
        return zero_floor_decimal(Decimal(value))
    except Exception as exc:
        raise GenericPdfError(
            f"Unable to interpret Generic {label} reading: {value!r}"
        ) from exc


def _display_reading(value: str, label: str) -> str:
    return zero_floor_text(value, _decimal_reading(value, label))


def _buffer(cv1: str, rv: str) -> str:
    try:
        result = _decimal_reading(cv1, "CV1") - _decimal_reading(rv, "RV")
    except Exception as exc:
        raise GenericPdfError(
            f"Unable to calculate RPZA buffer from CV1={cv1!r}, RV={rv!r}"
        ) from exc

    return f"{result:.1f}"


def _validate_renderer_input(data: GenericReportData):
    service = data.service_type.upper()
    assembly = data.assembly_type.upper()
    installation = data.installation_type.strip().lower()

    if service not in {"D", "F", "I"}:
        raise GenericPdfError(
            f"Unsupported Generic service type: {data.service_type!r}"
        )

    if assembly not in {"D", "R"}:
        raise GenericPdfError(
            f"Unsupported Generic assembly type: {data.assembly_type!r}"
        )

    if installation not in {"containment", "isolation"}:
        raise GenericPdfError(
            f"Unsupported installation type: {data.installation_type!r}"
        )

    if assembly == "R" and not data.rv:
        raise GenericPdfError(
            "RPZA report requires an RV reading or the approved DNO token."
        )

    if assembly == "R" and data.rv.strip().upper() == "DNO" and data.passed:
        raise GenericPdfError(
            "RPZA PASS report cannot use RV: DNO."
        )


def render_generic_report(
    blank_path: str | Path,
    output_path: str | Path,
    data: GenericReportData,
):
    """
    Render one flattened Generic backflow report.

    Current development scope:
    - PASS DCVA
    - PASS RPZA
    - Containment / Isolation
    - Domestic / Fire / Irrigation
    - Optional supply pressure
    """

    _validate_renderer_input(data)

    blank_path = Path(blank_path)
    output_path = Path(output_path)

    if not blank_path.exists():
        raise GenericPdfError(
            f"Generic Blank Master not found: {blank_path}"
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)

    service = data.service_type.upper()
    assembly = data.assembly_type.upper()
    installation = data.installation_type.strip().lower()

    overlay_buffer = BytesIO()
    c = canvas.Canvas(overlay_buffer, pagesize=(612, 792))

    # --------------------------------------------------
    # Customer / inspection
    # --------------------------------------------------

    _draw_text(c, 428, 733, data.date_of_test)

    _draw_text(c, 109, 678.5, data.customer_name)
    _draw_text(c, 107, 659.5, data.street)
    _draw_text(c, 349, 659.5, data.city)
    _draw_text(c, 471, 659.5, data.state)
    _draw_text(c, 531, 659.5, data.postal_code)

    # --------------------------------------------------
    # Assembly
    # --------------------------------------------------

    _draw_text(c, 512, 623.5, _format_size(data.size))
    _draw_text(c, 99, 604.5, data.manufacturer)
    _draw_text(c, 251, 604.5, data.model)
    _draw_text(c, 469, 604.5, data.serial_number)
    _draw_text(c, 130, 585.5, data.assembly_location)

    # Optional Generic supply pressure
    _draw_text(c, 531, 585.5, data.supply_pressure)

    # --------------------------------------------------
    # Gauge
    # --------------------------------------------------

    _draw_text(c, 308, 374, data.gauge_make)
    _draw_text(c, 493, 374, data.gauge_model)
    _draw_text(c, 296, 352, data.gauge_serial)
    _draw_text(
        c,
        506,
        352,
        data.gauge_calibration_date,
        CAL_DATE_SIZE,
    )

    # --------------------------------------------------
    # Tester
    # --------------------------------------------------

    _draw_text(c, 328, 314, data.tester_name)
    _draw_text(c, 289, 295, data.att_number)
    _draw_text(c, 466, 295, data.rt_number)
    _draw_text(c, 281, 273, data.telephone)

    # --------------------------------------------------
    # Remarks
    # --------------------------------------------------

    _draw_bounded_text(
        c,
        235,
        236,
        data.remarks,
        max_width=340,
        size=REMARKS_SIZE,
    )

    signature = (
        data.tester_signature
        if data.tester_signature is not None
        else data.tester_name
    )

    _draw_text(c, 109, 95, signature, SIGNATURE_SIZE)
    _draw_text(c, 481, 95, data.signature_date, 12)

    # --------------------------------------------------
    # Installation checkbox
    # --------------------------------------------------

    if installation == "containment":
        _draw_check(c, CHECKS["Containment"])
    else:
        _draw_check(c, CHECKS["Isolation"])

    # --------------------------------------------------
    # Service checkbox
    # --------------------------------------------------

    service_check = {
        "D": "Domestic",
        "F": "Fire Protection",
        "I": "Irrigation",
    }[service]

    _draw_check(c, CHECKS[service_check])

    # --------------------------------------------------
    # Assembly-specific test section
    # --------------------------------------------------

    if assembly == "D":
        _draw_check(c, CHECKS["DCVA"])

        cv1 = _decimal_reading(data.cv1, "CV1")
        cv2 = _decimal_reading(data.cv2, "CV2")

        _draw_check(
            c,
            CHECKS[
                "DCVA_CV1_Closed"
                if cv1 >= Decimal("1.0")
                else "DCVA_CV1_Leaked"
            ],
        )
        _draw_text(c, 349, 475, _display_reading(data.cv1, "CV1"), READING_SIZE)

        _draw_check(
            c,
            CHECKS[
                "DCVA_CV2_Closed"
                if cv2 >= Decimal("1.0")
                else "DCVA_CV2_Leaked"
            ],
        )
        _draw_text(c, 349, 416, _display_reading(data.cv2, "CV2"), READING_SIZE)

        # Per adopted Generic rule:
        # Check Outlet SOV remains blank for DCVA.

    elif assembly == "R":
        _draw_check(c, CHECKS["RPZA"])

        cv1 = _decimal_reading(data.cv1, "CV1")
        cv2 = _decimal_reading(data.cv2, "CV2")
        rv_did_not_open = data.rv.strip().upper() == "DNO"

        _draw_check(
            c,
            CHECKS[
                "RPZA_CV1_Closed"
                if cv1 >= Decimal("5.0")
                else "RPZA_CV1_Leaked"
            ],
        )

        if rv_did_not_open:
            _draw_check(c, CHECKS["RPZA_RV_DidNotOpen"])
        else:
            _decimal_reading(data.rv, "RV")
            _draw_text(c, 108, 433, _display_reading(data.rv, "RV"), READING_SIZE)

        _draw_check(
            c,
            CHECKS[
                "RPZA_CV2_Closed"
                if cv2 >= Decimal("1.0")
                else "RPZA_CV2_Leaked"
            ],
        )

        _draw_text(c, 51, 314, _display_reading(data.cv1, "CV1"), READING_SIZE)

        if not rv_did_not_open:
            _draw_text(c, 51, 295, _display_reading(data.rv, "RV"), READING_SIZE)
            _draw_text(
                c,
                51,
                276,
                _buffer(data.cv1, data.rv),
                READING_SIZE,
            )

        _draw_check(c, CHECKS["RPZA_Outlet_Closed"])
        _draw_text(c, 51, 179, _display_reading(data.cv2, "CV2"), READING_SIZE)

    # --------------------------------------------------
    # Overall result
    # --------------------------------------------------

    _draw_check(
        c,
        CHECKS["Passed" if data.passed else "Failed"],
    )

    c.save()
    overlay_buffer.seek(0)

    # --------------------------------------------------
    # Merge with approved Blank Master
    # --------------------------------------------------

    blank_reader = PdfReader(blank_path)

    if len(blank_reader.pages) != 1:
        raise GenericPdfError(
            "Generic Blank Master must contain exactly one page."
        )

    overlay_reader = PdfReader(overlay_buffer)

    page = blank_reader.pages[0]
    page.merge_page(overlay_reader.pages[0])

    # Remove all interactive widgets.
    # Printed form artwork and empty checkbox outlines remain.
    if "/Annots" in page:
        del page["/Annots"]

    writer = PdfWriter()
    writer.add_page(page)

    with output_path.open("wb") as output_file:
        writer.write(output_file)

    # --------------------------------------------------
    # Structural verification
    # --------------------------------------------------

    verify = PdfReader(output_path)

    if len(verify.pages) != 1:
        raise GenericPdfError(
            "Rendered Generic report has unexpected page count."
        )

    if verify.pages[0].get("/Annots"):
        raise GenericPdfError(
            "Rendered Generic report still contains annotations."
        )

    if "/AcroForm" in verify.trailer["/Root"]:
        raise GenericPdfError(
            "Rendered Generic report still contains an AcroForm."
        )

    return output_path
