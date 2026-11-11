# All populated identities and identifiers in these fixtures are synthetic.
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pypdf import PdfReader
from reportlab.pdfgen import canvas

import project_fred.conway_pdf as conway_pdf
from project_fred.conway_pdf import (
    ConwayPdfError,
    ConwayReportData,
    render_conway_report,
)


def make_blank(path):
    c = canvas.Canvas(
        str(path),
        pagesize=(612, 792),
    )
    c.showPage()
    c.save()


def dcva_data(**changes):
    values = dict(
        date_of_test="07/27/2026",
        test_time="0800 AM",

        customer_name='Example Site 05',
        service_address='106 Example St, Example City 02, AR 00000',

        service_type="F",
        assembly_type="D",

        size="4 in.",
        manufacturer="AMES",
        model="C300",
        serial_number='SYN006',
        assembly_location="WAREHOUSE",
        height="18",
        freeze_protection="IB",

        cv1="2.8",
        cv2="3.8",

        application_type="fire",

        tester_name='Test Tech 03',
        signature_name='Test Tech 03',
        tester_phone='202-555-0101',
        att_number='T01',
        gauge_calibration_date="02/17/2026",

        flood_protection=True,
    )

    values.update(changes)

    return ConwayReportData(**values)


def rpza_data(**changes):
    values = dict(
        date_of_test="08/04/2026",
        test_time="1230 PM",

        customer_name='Example Site 06',
        service_address='107 Example St, Example City 02, AR 00000',

        service_type="D",
        assembly_type="R",

        size="2 in.",
        manufacturer="WATTS",
        model="LF009M2QT",
        serial_number='SYN007',
        assembly_location="PARKING LOT",
        height="18",
        freeze_protection="HB",

        cv1="9.4",
        rv="2.4",
        cv2="1.8",

        application_type="commercial",

        tester_name='Test Tech 03',
        signature_name='Test Tech 03',
        tester_phone='202-555-0101',
        att_number='T01',
        gauge_calibration_date="02/17/2026",

        flood_protection=True,
        new_installation=False,
    )

    values.update(changes)

    return ConwayReportData(**values)


class ConwayPdfTests(unittest.TestCase):
    def test_zero_floor_keeps_reviewed_fail_cases_and_prints_zero(self):
        cases = (
            (dcva_data(passed=False, cv1="-0.0", cv2="1.2",
                       remarks="CV1 below minimum."), "dcva_cv1", "DCVA_CV1"),
            (dcva_data(passed=False, cv1="1.2", cv2="-0.5",
                       remarks="CV2 below minimum."), "dcva_cv2", "DCVA_CV2"),
            (rpza_data(passed=False, cv1="-3.0", rv=None, cv2="1.2",
                       rpza_branch_state="NOT_APPLICABLE",
                       rpza_branch_reason="CV1_FAILED",
                       remarks="CV1 below minimum."), "rpza_cv1", "RPZA_CV1"),
            (rpza_data(passed=False, cv1="8.0", rv="-0.5", cv2="1.2",
                       remarks="RV opened below minimum."), "rpza_rv", "RPZA_RV"),
        )
        for data, field, expected_case in cases:
            with self.subTest(field=field, source=getattr(data, field.split("_")[-1], None)):
                self.assertEqual(conway_pdf.select_conway_failure_case(
                    data.assembly_type, data.cv1, data.cv2, data.rv,
                    data.rpza_branch_state, data.rpza_branch_reason,
                ), expected_case)
                with patch("project_fred.conway_pdf._draw_text_box",
                           wraps=conway_pdf._draw_text_box) as drawn:
                    output = self.render(data)
                values = [call.args[2] for call in drawn.call_args_list
                          if call.args[1] == conway_pdf.R[field]]
                self.assertEqual(values, ["0"])
                text = PdfReader(output).pages[0].extract_text()
                self.assertNotIn("-0.5", text)
                self.assertNotIn("-3.0", text)
                self.assertNotIn("-0.0", text)
                if expected_case == "RPZA_RV":
                    buffers = [call.args[2] for call in drawn.call_args_list
                               if call.args[1] == conway_pdf.R["rpza_buffer"]]
                    self.assertEqual(buffers, ["8.0"])

    def test_seven_reviewed_fail_patterns_in_flat_pdf(self):
        cases = (
            ("D", "0.8", "", "1.4", (2, 3, 4), None),
            ("D", "1.4", "", "0.8", (1,), None),
            ("R", "5.0", "2.2", "1.2", (1, 2, 4, 5, 6), "2.8"),
            ("R", "7.6", "2.5", "0.8", (1, 2, 3), "5.1"),
            ("R", "7.6", "1.5", "1.2", (1, 3, 4, 5, 6), "6.1"),
            ("R", "7.6", "DNO", "1.2", (1, 4, 5, 6), None),
            ("R", "4.8", "", "1.2", (4, 5, 6), None),
        )
        for kind, cv1, rv, cv2, rows, buffer in cases:
            with self.subTest(kind=kind, cv1=cv1, rv=rv, cv2=cv2):
                metadata = (dict(rpza_branch_state="NOT_APPLICABLE",
                                 rpza_branch_reason="CV1_FAILED") if cv1 == "4.8" else {})
                data = dcva_data(assembly_type=kind, cv1=cv1, rv=rv, cv2=cv2,
                    passed=False, flood_protection=None, application_type="commercial",
                    remarks="Supplied failure; CONF #123", **metadata)
                reader = PdfReader(self.render(data))
                self.assertEqual(len(reader.pages), 1)
                page = reader.pages[0]
                self.assertFalse(page.get("/Annots"))
                self.assertNotIn("/AcroForm", reader.trailer["/Root"])
                prefix = "dcva" if kind == "D" else "rpza"
                expected = {"freeze_yes", "inside", "flood_yes", prefix, "commercial",
                            "air_gap_no" if kind == "D" else "air_gap_yes",
                            "strainer_no" if kind == "D" else "strainer_yes"}
                expected.update(f"{prefix}_pass_{row}" for row in rows)
                starts = [args for args, op in page.get_contents().operations if op == b"m"]
                # Check the actual vectors, including every unchecked box.
                for name, (x1, y1, x2, y2) in conway_pdf.C.items():
                    size = min(x2 - x1, y2 - y1)
                    x, y = (x1 + x2) / 2 - .24 * size, (y1 + y2) / 2 - .01 * size
                    count = sum(abs(float(a[0]) - x) < .01 and abs(float(a[1]) - y) < .01
                                for a in starts)
                    self.assertEqual(count, int(name in expected), name)
                self.assertEqual(len(starts), 2 * len(expected))
                positioned = []
                def visit(text, cm, tm, font, size):
                    if text.strip():
                        positioned.append((float(tm[4]), float(tm[5]), text.strip()))
                text = page.extract_text(visitor_text=visit)
                self.assertIn(data.remarks, text)
                self.assertNotIn("DNO", text)
                def field(name):
                    x1, y1, x2, y2 = conway_pdf.R[name]
                    return [value for x, y, value in positioned if x1 <= x <= x2 and y1 <= y <= y2]
                self.assertEqual(field(f"{prefix}_cv1"), [cv1])
                self.assertEqual(field(f"{prefix}_cv2"), [cv2])
                self.assertEqual(field("rpza_rv"), [rv] if buffer is not None else [])
                self.assertEqual(field("rpza_buffer"), [buffer] if buffer is not None else [])

    def test_failure_selector_boundaries(self):
        cases = (
            ("D", "0.999", "1.0", "", "DCVA_CV1"),
            ("D", "1.0", "0.999", "", "DCVA_CV2"),
            ("D", "1.0", "1.0", "", None),
            ("R", "5.0", "1.0", "2.0", None),
            ("R", "5.0", "1.0", "2.001", "RPZA_BUFFER"),
            ("R", "5.0", "1.0", "1.999", "RPZA_RV"),
            ("R", "5.0", "0.999", "2.0", "RPZA_CV2"),
            ("R", "5.0", "1.0", " dno ", "RPZA_DNO"),
            ("R", "5.0", "0.999", "DNO", None),
            ("R", "5.0", "0.999", "2.001", None),
            ("R", "5.0", "0.999", "1.999", None),
        )
        for kind, cv1, cv2, rv, expected in cases:
            with self.subTest(case=(kind, cv1, cv2, rv)):
                self.assertEqual(conway_pdf.select_conway_failure_case(kind, cv1, cv2, rv), expected)

    def test_fail_rejects_invalid_readings_and_unsupported_combinations(self):
        changes = [dict(assembly_type="D", cv1="0.8", cv2="0.8", rv=""),
                   dict(cv1="4.8", rv="2.0"), dict(rv="DNO", cv2="0.8"),
                   dict(cv1="5.0", rv="2.2", cv2="0.8"),
                   dict(cv1="7.6", rv="1.5", cv2="0.8"),
                   dict(cv1="4.8", rv="", rpza_branch_state="NOT_APPLICABLE"),
                   dict(cv1="4.8", rv="", rpza_branch_reason="CV1_FAILED")]
        for field in ("cv1", "rv", "cv2"):
            changes.extend({field: value} for value in ("", "bad", "NaN", "sNaN", "Infinity", "-Infinity"))
        for change in changes:
            with self.subTest(change=change), self.assertRaises(ConwayPdfError):
                self.render(rpza_data(passed=False, remarks="Supplied failure.", **change))

    def test_fail_rejects_conflicting_flood_oe_and_missing_explanation(self):
        changes = [dict(flood_protection=False), dict(freeze_protection="OE")]
        changes += [dict(remarks=remark) for remark in ("", " ", "CONF #123", "Confirmation No. 123")]
        for change in changes:
            values = dict(passed=False, cv1="0.8", remarks="CV1 below minimum.")
            values.update(change)
            with self.subTest(change=change), self.assertRaises(ConwayPdfError):
                self.render(dcva_data(**values))

    def test_pass_checkbox_patterns_and_optional_flood_unchanged(self):
        for factory, prefix, count in ((dcva_data, "dcva", 4), (rpza_data, "rpza", 6)):
            for flood in (None, False, True):
                with self.subTest(prefix=prefix, flood=flood):
                    rects = self.checked_rectangles(factory(flood_protection=flood))
                    for row in range(1, count + 1):
                        self.assertIn(conway_pdf.C[f"{prefix}_pass_{row}"], rects)
                    self.assertEqual(conway_pdf.C["flood_yes"] in rects, flood is True)
                    self.assertEqual(conway_pdf.C["flood_no"] in rects, flood is False)


    def render(self, data):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)

        root = Path(temp.name)

        blank = root / "blank.pdf"
        output = root / "report.pdf"

        make_blank(blank)

        render_conway_report(
            blank_path=blank,
            output_path=output,
            data=data,
        )

        return output


    def checked_rectangles(self, data):
        original = conway_pdf._draw_check

        with patch(
            "project_fred.conway_pdf._draw_check",
            wraps=original,
        ) as mocked:
            self.render(data)

        return [
            call.args[1]
            for call in mocked.call_args_list
        ]


    def test_dcva_pass_renders_flat_pdf(self):
        output = self.render(
            dcva_data()
        )

        reader = PdfReader(output)

        self.assertEqual(
            len(reader.pages),
            1,
        )

        self.assertFalse(
            reader.pages[0].get("/Annots")
        )

        self.assertNotIn(
            "/AcroForm",
            reader.trailer["/Root"],
        )

        text = reader.pages[0].extract_text()

        self.assertIn(
            'Example Site 05',
            text,
        )
        self.assertIn("C300", text)
        self.assertIn('SYN006', text)
        self.assertIn("2.8", text)
        self.assertIn("3.8", text)
        self.assertIn('Test Tech 03', text)
        self.assertIn("02/17/2026", text)


    def test_rpza_renders_buffer(self):
        output = self.render(
            rpza_data()
        )

        text = (
            PdfReader(output)
            .pages[0]
            .extract_text()
        )

        self.assertIn("9.4", text)
        self.assertIn("2.4", text)
        self.assertIn("7.0", text)
        self.assertIn("1.8", text)


    def test_dcva_marks_no_air_gap_and_no_strainer(self):
        rects = self.checked_rectangles(
            dcva_data()
        )

        self.assertIn(
            conway_pdf.C["dcva"],
            rects,
        )
        self.assertIn(
            conway_pdf.C["air_gap_no"],
            rects,
        )
        self.assertIn(
            conway_pdf.C["strainer_no"],
            rects,
        )

        self.assertNotIn(
            conway_pdf.C["air_gap_yes"],
            rects,
        )
        self.assertNotIn(
            conway_pdf.C["strainer_yes"],
            rects,
        )


    def test_rpza_marks_yes_air_gap_and_yes_strainer(self):
        rects = self.checked_rectangles(
            rpza_data()
        )

        self.assertIn(
            conway_pdf.C["rpza"],
            rects,
        )
        self.assertIn(
            conway_pdf.C["air_gap_yes"],
            rects,
        )
        self.assertIn(
            conway_pdf.C["strainer_yes"],
            rects,
        )

        self.assertNotIn(
            conway_pdf.C["air_gap_no"],
            rects,
        )
        self.assertNotIn(
            conway_pdf.C["strainer_no"],
            rects,
        )


    def test_freeze_none_marks_no_and_none(self):
        rects = self.checked_rectangles(
            dcva_data(
                freeze_protection="N"
            )
        )

        self.assertIn(
            conway_pdf.C["freeze_no"],
            rects,
        )
        self.assertIn(
            conway_pdf.C["none"],
            rects,
        )
        self.assertNotIn(
            conway_pdf.C["freeze_yes"],
            rects,
        )


    def test_oe_freeze_protection_stops_until_mapped(self):
        with self.assertRaises(
            ConwayPdfError
        ):
            self.render(
                dcva_data(
                    freeze_protection="OE"
                )
            )


    def test_application_type_must_be_explicit(self):
        with self.assertRaises(
            ConwayPdfError
        ):
            self.render(
                dcva_data(
                    application_type=""
                )
            )


    def test_rpza_requires_rv(self):
        with self.assertRaises(
            ConwayPdfError
        ):
            self.render(
                rpza_data(
                    rv=None
                )
            )


    def test_fail_result_with_passing_readings_is_rejected(self):
        with self.assertRaises(
            ConwayPdfError
        ):
            self.render(
                dcva_data(
                    passed=False
                )
            )


if __name__ == "__main__":
    unittest.main()
