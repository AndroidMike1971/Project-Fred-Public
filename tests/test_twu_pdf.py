# All populated identities and identifiers in these fixtures are synthetic.
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pypdf import PdfReader
from reportlab.pdfgen import canvas

import project_fred.twu_pdf as twu_pdf
from project_fred.twu_pdf import (
    TwuPdfError,
    TwuReportData,
    render_twu_report,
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
        customer_name='Example Site 21',
        service_address='114 Example St, Example City 06, TX 00000',

        assembly_type="DCVA",
        manufacturer="AMES",
        model="C300",
        size='4"',
        serial_number='SYN025',
        assembly_location="PUMP ROOM",
        assembly_serves="FIRE",

        reason_for_test="ANNUAL",
        code_compliant=True,
        auxiliary_supply=False,

        initial_date="08/29/26",
        initial_time="11:45",
        first_check="2.8",
        second_check="3.8",
        first_check_condition="CLOSED TIGHT",
        second_check_condition="CLOSED TIGHT",

        repairs_main="NONE",
        remarks="PRODUCTION MAPPING PROOF - DCVA PASS",

        gauge_use="POTABLE",
        gauge_make_model="WILKINS TK-9A",
        gauge_serial='G00001',
        gauge_accuracy_date="02/17/2026",

        company_name='Example Co 01',
        company_address='113 Example St\nExample City 01, AR 00000',
        company_phone='202-555-0101',

        tester_name='Test Tech 01',
        tester_signature='Test Tech 01',
        tester_license='T01',
        tester_license_expiration="TEST DATE",
    )

    values.update(changes)
    return TwuReportData(**values)


def rpba_data(**changes):
    values = dict(
        customer_name='Example Site 22',
        service_address='109 Example St, Example City 06, TX 00000',

        assembly_type="RPBA",
        manufacturer="WILKINS",
        model="975XL",
        size='2"',
        serial_number='SYN026',
        assembly_location="RISER ROOM",
        assembly_serves="DOMESTIC",

        reason_for_test="ANNUAL",
        code_compliant=True,
        auxiliary_supply=False,

        initial_date="08/29/26",
        initial_time="11:30",
        first_check="9.4",
        second_check="1.8",
        relief_valve="2.4",
        first_check_condition="CLOSED TIGHT",
        second_check_condition="CLOSED TIGHT",
        relief_valve_condition="OPENED",

        repairs_main="NONE",
        remarks="PRODUCTION MAPPING PROOF - RPBA PASS",

        gauge_use="POTABLE",
        gauge_make_model="WILKINS TK-9A",
        gauge_serial='G00001',
        gauge_accuracy_date="02/17/2026",

        company_name='Example Co 01',
        company_address='113 Example St\nExample City 01, AR 00000',
        company_phone='202-555-0101',

        tester_name='Test Tech 01',
        tester_signature='Test Tech 01',
        tester_license='T01',
        tester_license_expiration="TEST DATE",
    )

    values.update(changes)
    return TwuReportData(**values)


def cv1_termination_data(**changes):
    values = dict(
        passed=False, first_check="3.2", first_check_condition="LEAKED",
        second_check="1.6", second_check_condition="CLOSED TIGHT",
        relief_valve="", relief_valve_condition="", repairs_main="NONE",
        remarks="CV1 BELOW 5 PSI MINIMUM",
    )
    values.update(changes)
    return rpba_data(**values)


def dcva_cv1_data(**changes):
    values = dict(passed=False, first_check="0.6", first_check_condition="LEAKED",
                  second_check="1.6", remarks="")
    values.update(changes)
    return dcva_data(**values)


def numeric_rv_fail_data(**changes):
    values = dict(passed=False, first_check="8.0", second_check="1.6",
                  relief_valve="1.6", remarks="")
    values.update(changes)
    return rpba_data(**values)


def uatt_data(kind="RPBA", **changes):
    values = dict(outcome="UATT", passed=None, first_check="", first_check_condition="",
                  second_check="", second_check_condition="", relief_valve="",
                  relief_valve_condition="", remarks="Assembly winterized", repairs_main="NONE")
    values.update(changes)
    return (rpba_data if kind == "RPBA" else dcva_data)(**values)


def dcva_combined_data(**changes):
    values = dict(outcome="FAIL", passed=False, first_check="0.6", first_check_condition="LEAKED",
                  second_check="0.6", second_check_condition="LEAKED", remarks="")
    values.update(changes)
    return dcva_data(**values)


def numeric_rv_cv2_fail_data(**changes):
    values = dict(outcome="FAIL", passed=False, second_check="0.6", second_check_condition="LEAKED")
    values.update(changes)
    return numeric_rv_fail_data(**values)


def rpba_combined_data(**changes):
    values = dict(outcome="FAIL", passed=False, second_check="0.6",
                  second_check_condition="LEAKED", remarks="")
    values.update(changes)
    return cv1_termination_data(**values)


def pressure_difference_data(**changes):
    values = dict(outcome="FAIL", passed=False, first_check="5.0",
                  second_check="1.6", relief_valve="2.1", remarks="")
    values.update(changes)
    return rpba_data(**values)


class TwuPdfTests(unittest.TestCase):

    def test_uatt_rejects_status_only_reasons_for_both_assemblies(self):
        for kind in ("RPBA", "DCVA"):
            for reason in ("Assembly Passed", "PASS / FAIL", "PASS", "FAIL", "FAILED",
                           "NONE", "N/A", "NA", "UNKNOWN", "", "  ", "TWU CONF #123",
                           "UATT: Assembly Passed.", "Test result: FAIL", "Assembly was passed"):
                with self.subTest(kind=kind, reason=reason):
                    with self.assertRaises(twu_pdf.TwuPdfError):
                        twu_pdf.validate_twu_performance(uatt_data(kind, remarks=reason))

    def test_uatt_accepts_brief_and_free_form_factual_reasons_verbatim(self):
        from copy import deepcopy
        for kind in ("RPBA", "DCVA"):
            for reason in ("Assembly winterized", "Water supply shut off", "Test cocks inaccessible",
                           "Unable to access assembly", "Gate locked", "Meter removed by utility",
                           "UATT: keyholder absent", "Test cock failed to open"):
                with self.subTest(kind=kind, reason=reason):
                    data = uatt_data(kind, remarks="  " + reason + "  ")
                    before = deepcopy(data)
                    self.assertEqual(twu_pdf.validate_twu_performance(data), "UATT")
                    self.assertEqual(data, before)

    def test_pressure_difference_exact_rendering_and_dynamic_remarks(self):
        for first, rv, second, difference in (
            ("5.0", "2.1", "1.6", "2.9"), ("6.0", "3.1", "1.6", "2.9"),
            ("5.5", "2.6", "1.6", "2.9"), ("5.0", "2.5", "1.0", "2.5"),
            ("5.00", "3.00", "1.6", "2"), ("5.0", "5.0", "1.6", "0"),
            ("5.0", "5.5", "1.6", "-0.5"),
        ):
            for remark in ("", "   ", "Assembly Failed", "  Differential below minimum  "):
                with self.subTest(first=first, rv=rv, remark=remark):
                    data = pressure_difference_data(first_check=first, relief_valve=rv,
                                                    second_check=second, remarks=remark)
                    before = vars(data).copy()
                    self.assertEqual(twu_pdf.validate_twu_performance(data), "RPBA_PRESSURE_DIFFERENCE_FAIL")
                    with patch("project_fred.twu_pdf._draw_check", wraps=twu_pdf._draw_check) as checks, patch(
                        "project_fred.twu_pdf._draw_text_box", wraps=twu_pdf._draw_text_box
                    ) as fields:
                        output = self.render(data)
                    self.assertEqual([call.args[1] for call in checks.call_args_list], [
                        twu_pdf.C[name] for name in (
                            "rpba", "reason_existing", "code_yes", "aux_no", "fail",
                            "initial_first_closed", "initial_second_closed", "gauge_potable",
                        )
                    ])
                    expected = remark if remark.strip() else (
                        f"CV1 TO RELIEF VALVE DIFFERENTIAL {difference} PSI - BELOW 3 PSI MINIMUM"
                    )
                    drawn = [(call.args[1], call.args[2]) for call in fields.call_args_list]
                    for name, value in (("initial_first", first), ("initial_second", second),
                                        ("initial_relief", rv), ("repair_main", "None"), ("remarks_1", expected)):
                        self.assertIn((twu_pdf.R[name], value), drawn)
                    self.assertFalse(any(250 <= rect[1] <= 328 for rect, _ in drawn))
                    self.assertFalse(any("buffer" in name.lower() for name in vars(data)))
                    self.assertFalse(any("buffer" in name.lower() for name in twu_pdf.R))
                    reader = PdfReader(output)
                    self.assertEqual(len(reader.pages), 1)
                    self.assertNotIn("/Annots", reader.pages[0])
                    self.assertNotIn("/AcroForm", reader.trailer["/Root"])
                    text = reader.pages[0].extract_text()
                    for value in (first, second, rv, "None", expected.strip()):
                        self.assertIn(value, text)
                    self.assertNotIn("buffer", text.lower())
                    if remark.strip():
                        self.assertNotIn("CV1 TO RELIEF VALVE DIFFERENTIAL", text)
                    self.assertEqual(vars(data), before)

    def test_pressure_difference_direct_rejections(self):
        changes = [{"outcome": "PASS", "passed": True}, {"outcome": "UATT", "passed": None}]
        invalid_numbers = ("", "abc", "NaN", "sNaN", "Infinity", "-Infinity")
        for field, values in (
            ("first_check", ("4.9", "-0.5") + invalid_numbers),
            ("second_check", ("0.9", "-0.5") + invalid_numbers),
            ("relief_valve", ("2.0", "DNO") + invalid_numbers),
            ("first_check_condition", ("", "LEAKED", 'SYN003')),
            ("second_check_condition", ("", "LEAKED", 'SYN003')),
            ("relief_valve_condition", ("", "DID NOT OPEN", 'SYN003')),
            ("repairs_main", ("", "REPAIRED")),
            ("remarks", ("FAIL", "FAILED", "NONE", "N/A", "NA", "UNKNOWN", "123", "TWU CONF #123")),
        ):
            changes.extend({field: value} for value in values)
        for field in (
            "air_inlet_reading", "air_inlet_condition", "check_valve_reading", "check_valve_condition",
            "after_repair_date", "after_repair_time", "after_repair_first_check", "after_repair_second_check",
            "after_repair_relief_valve", "after_repair_air_inlet", "after_repair_check_valve",
        ):
            changes.append({field: "0"})
        changes.extend([
            dict(first_check="4.9", first_check_condition="LEAKED"),
            dict(first_check="4.9", first_check_condition="LEAKED", relief_valve="DNO"),
            dict(second_check="0.6", second_check_condition="LEAKED"),
        ])
        for change in changes:
            with self.subTest(change=change):
                with self.assertRaises(TwuPdfError):
                    self.render(pressure_difference_data(**change))

    def test_pressure_difference_passing_boundaries_and_zero_floor(self):
        for first, rv, expected in (
            ("5.0", "2.0", "PASS"), ("5.1", "2.0", "PASS"),
        ):
            with self.subTest(first=first, rv=rv):
                self.assertEqual(twu_pdf.validate_twu_performance(pressure_difference_data(
                    first_check=first, relief_valve=rv, outcome="PASS", passed=True)), expected)
                with self.assertRaises(TwuPdfError):
                    self.render(pressure_difference_data(first_check=first, relief_valve=rv))
        # Zero-floor each reading, not the signed calculated difference.
        data = pressure_difference_data(relief_valve="-0.5")
        self.assertEqual(twu_pdf.validate_twu_performance(data), "RPBA_NUMERIC_RV_FAIL")
        with patch("project_fred.twu_pdf._draw_text_box", wraps=twu_pdf._draw_text_box) as fields:
            self.render(data)
        drawn = [(call.args[1], call.args[2]) for call in fields.call_args_list]
        self.assertIn((twu_pdf.R["initial_relief"], "0"), drawn)
        self.assertIn((twu_pdf.R["remarks_1"], "RELIEF VALVE BELOW 2 PSI MINIMUM"), drawn)
        self.assertEqual(data.relief_valve, "-0.5")

    def test_numeric_rv_cv2_exact_rendering_and_remark_precedence(self):
        self.assertEqual(twu_pdf.R["initial_relief"], [326.16, 391.4, 346.32, 401.84])
        for second, rv, effective_second, effective_rv in (
            ("0.6", "1.6", "0.6", "1.6"), ("-0.5", "1.6", "0", "1.6"),
            ("0.6", "-0.5", "0.6", "0"),
        ):
            for remark in ("", "   ", "CV2 leaked and RV opened below minimum", "  RV and CV2 failed  "):
                with self.subTest(second=second, rv=rv, remark=remark):
                    data = numeric_rv_cv2_fail_data(second_check=second, relief_valve=rv, remarks=remark)
                    before = vars(data).copy()
                    self.assertEqual(twu_pdf.validate_twu_performance(data), "RPBA_NUMERIC_RV_CV2_FAIL")
                    with patch("project_fred.twu_pdf._draw_check", wraps=twu_pdf._draw_check) as checks, patch(
                        "project_fred.twu_pdf._draw_text_box", wraps=twu_pdf._draw_text_box
                    ) as fields:
                        output = self.render(data)
                    self.assertEqual([call.args[1] for call in checks.call_args_list], [
                        twu_pdf.C[name] for name in (
                            "rpba", "reason_existing", "code_yes", "aux_no", "fail",
                            "initial_first_closed", "initial_second_leaked", "gauge_potable",
                        )
                    ])
                    expected = remark if remark.strip() else "CV2 BELOW 1 PSI MINIMUM; RELIEF VALVE BELOW 2 PSI MINIMUM"
                    drawn = [(call.args[1], call.args[2]) for call in fields.call_args_list]
                    for name, value in (("initial_first", "8.0"), ("initial_second", effective_second),
                                        ("initial_relief", effective_rv), ("repair_main", "None"), ("remarks_1", expected)):
                        self.assertIn((twu_pdf.R[name], value), drawn)
                    self.assertFalse(any(250 <= rect[1] <= 328 for rect, _ in drawn))
                    self.assertNotIn("buffer", twu_pdf.R)
                    reader = PdfReader(output)
                    self.assertEqual(len(reader.pages), 1)
                    self.assertNotIn("/Annots", reader.pages[0])
                    self.assertNotIn("/AcroForm", reader.trailer["/Root"])
                    text = reader.pages[0].extract_text()
                    for value in ("8.0", effective_second, effective_rv, "None", expected.strip()):
                        self.assertIn(value, text)
                    if remark.strip():
                        self.assertNotIn("CV2 BELOW 1 PSI MINIMUM; RELIEF VALVE BELOW 2 PSI MINIMUM", text)
                    self.assertNotIn("-0.5", text)
                    self.assertEqual(vars(data), before)

    def test_numeric_rv_cv2_direct_rejections_and_existing_boundaries(self):
        changes = [{"outcome": "PASS", "passed": True}, {"outcome": "UATT", "passed": None}]
        for field, values in (
            ("first_check", ("4.9", "4.5", "", "abc", "NaN", "sNaN", "Infinity", "-Infinity")),
            ("second_check", ("1.0", "", "abc", "NaN", "sNaN", "Infinity", "-Infinity")),
            ("relief_valve", ("2.0", "2.1", "", "abc", "NaN", "sNaN", "Infinity", "-Infinity", "DNO")),
            ("first_check_condition", ("", "LEAKED", 'SYN003')),
            ("second_check_condition", ("", "CLOSED TIGHT", 'SYN003')),
            ("relief_valve_condition", ("", "DID NOT OPEN", 'SYN003')),
            ("repairs_main", ("", "REPAIRED")),
            ("remarks", ("FAIL", "FAILED", "NONE", "N/A", "NA", "UNKNOWN", "123", "TWU CONF #123")),
        ):
            changes.extend({field: value} for value in values)
        for field in (
            "air_inlet_reading", "air_inlet_condition", "check_valve_reading", "check_valve_condition",
            "after_repair_date", "after_repair_time", "after_repair_first_check", "after_repair_second_check",
            "after_repair_relief_valve", "after_repair_air_inlet", "after_repair_check_valve",
        ):
            changes.append({field: "0"})
        for change in changes:
            with self.subTest(change=change):
                with self.assertRaises(TwuPdfError):
                    self.render(numeric_rv_cv2_fail_data(**change))
        self.assertEqual(twu_pdf.validate_twu_performance(numeric_rv_cv2_fail_data(
            second_check="1.0", second_check_condition="CLOSED TIGHT")), "RPBA_NUMERIC_RV_FAIL")
        # Difference 3.0 is reachable at CV1 5.0/RV 2.0, outside the low-RV classification.
        self.assertEqual(twu_pdf.validate_twu_performance(numeric_rv_cv2_fail_data(
            first_check="5.0", relief_valve="2.0", remarks="CV2 leaked")), "RPBA_CV2_FAIL")
        with self.assertRaises(TwuPdfError):
            twu_pdf.validate_twu_performance(numeric_rv_cv2_fail_data(
                first_check="5.0", relief_valve="2.1", remarks="Pressure difference below minimum"))
        with self.assertRaises(TwuPdfError):
            twu_pdf.validate_twu_performance(numeric_rv_cv2_fail_data(first_check="4.5", relief_valve="1.6"))


    def test_existing_fail_cases_render_brief_supplied_remarks_verbatim(self):
        cases = [
            cv1_termination_data(), numeric_rv_fail_data(), numeric_rv_cv2_fail_data(),
            dcva_cv1_data(), dcva_combined_data(),
            dcva_data(passed=False, second_check="0.6", second_check_condition="LEAKED"),
            rpba_data(passed=False, second_check="0.6", second_check_condition="LEAKED"),
            rpba_data(passed=False, relief_valve="DNO", relief_valve_condition=""),
            rpba_data(passed=False, relief_valve="DNO", relief_valve_condition="",
                      second_check="0.6", second_check_condition="LEAKED"),
        ]
        for data in cases:
            data.remarks = "  Assembly Failed  "
            with self.subTest(case=twu_pdf.validate_twu_performance(data)):
                with patch("project_fred.twu_pdf._draw_multiline_remarks",
                           wraps=twu_pdf._draw_multiline_remarks) as remarks:
                    output = self.render(data)
                self.assertEqual(remarks.call_args.args[1], data.remarks)
                text = PdfReader(output).pages[0].extract_text()
                self.assertIn("Assembly Failed", text)
                self.assertNotIn("BELOW", text)
        # Isolated CV1 retains its adopted blank fallback under the clarified policy.
        text = PdfReader(self.render(cv1_termination_data(remarks=""))).pages[0].extract_text()
        self.assertIn("CV1 BELOW 5 PSI MINIMUM", text)

    def test_rpba_combined_exact_rendering_and_remark_precedence(self):
        for first, second, effective_first, effective_second in (
            ("3.2", "0.6", "3.2", "0.6"), ("-0.5", "0.6", "0", "0.6"),
            ("0.6", "-0.5", "0.6", "0"),
        ):
            for remark in ("", "   ", "Assembly Failed", "Both checks leaked", "CV1 and CV2 failed", "  Assembly Failed  "):
                with self.subTest(first=first, second=second, remark=remark):
                    data = rpba_combined_data(first_check=first, second_check=second, remarks=remark)
                    before = vars(data).copy()
                    self.assertEqual(twu_pdf.validate_twu_performance(data), "RPBA_CV1_CV2_FAIL")
                    with patch("project_fred.twu_pdf._draw_check", wraps=twu_pdf._draw_check) as checks, patch(
                        "project_fred.twu_pdf._draw_text_box", wraps=twu_pdf._draw_text_box
                    ) as fields:
                        output = self.render(data)
                    self.assertEqual([call.args[1] for call in checks.call_args_list], [
                        twu_pdf.C[name] for name in (
                            "rpba", "reason_existing", "code_yes", "aux_no", "fail",
                            "initial_first_leaked", "initial_second_leaked", "gauge_potable",
                        )
                    ])
                    expected = remark if remark.strip() else "CV1 BELOW 5 PSI MINIMUM; CV2 BELOW 1 PSI MINIMUM"
                    drawn = [(call.args[1], call.args[2]) for call in fields.call_args_list]
                    for name, value in (("initial_first", effective_first), ("initial_second", effective_second),
                                        ("repair_main", "None"), ("remarks_1", expected)):
                        self.assertIn((twu_pdf.R[name], value), drawn)
                    self.assertFalse(any(rect == twu_pdf.R["initial_relief"] for rect, _ in drawn))
                    self.assertFalse(any(250 <= rect[1] <= 328 for rect, _ in drawn))
                    self.assertNotIn("buffer", twu_pdf.R)
                    reader = PdfReader(output)
                    self.assertEqual(len(reader.pages), 1)
                    self.assertNotIn("/Annots", reader.pages[0])
                    self.assertNotIn("/AcroForm", reader.trailer["/Root"])
                    text = reader.pages[0].extract_text()
                    for value in (effective_first, effective_second, "None", expected.strip()):
                        self.assertIn(value, text)
                    if remark.strip():
                        self.assertNotIn("CV1 BELOW 5 PSI MINIMUM; CV2 BELOW 1 PSI MINIMUM", text)
                    self.assertNotIn("-0.5", text)
                    self.assertEqual(vars(data), before)

    def test_rpba_combined_direct_rejections_and_isolated_classifications(self):
        changes = [{"outcome": "PASS", "passed": True}, {"outcome": "UATT", "passed": None}]
        for field, values in (
            ("first_check", ("5.0", "", "abc", "NaN", "sNaN", "Infinity", "-Infinity")),
            ("second_check", ("1.0", "", "abc", "NaN", "sNaN", "Infinity", "-Infinity")),
            ("first_check_condition", ("", "CLOSED TIGHT", 'SYN003')),
            ("second_check_condition", ("", "CLOSED TIGHT", 'SYN003')),
            ("relief_valve", ("0", "-0.5", "1.6", "DNO")),
            ("relief_valve_condition", ("OPENED", "DID NOT OPEN")),
            ("repairs_main", ("", "REPAIRED")),
            ("remarks", ("FAIL", "FAILED", "NONE", "N/A", "NA", "UNKNOWN", "123", "TWU CONF #123")),
        ):
            changes.extend({field: value} for value in values)
        for field in (
            "air_inlet_reading", "air_inlet_condition", "check_valve_reading", "check_valve_condition",
            "after_repair_date", "after_repair_time", "after_repair_first_check", "after_repair_second_check",
            "after_repair_relief_valve", "after_repair_air_inlet", "after_repair_check_valve",
        ):
            changes.append({field: "0"})
        for change in changes:
            with self.subTest(change=change):
                with self.assertRaises(TwuPdfError):
                    self.render(rpba_combined_data(**change))
        # At either passing boundary, retain the applicable isolated classification.
        self.assertEqual(twu_pdf.validate_twu_performance(rpba_combined_data(
            second_check="1.0", second_check_condition="CLOSED TIGHT")), "RPBA_CV1_TERMINATION_FAIL")
        self.assertEqual(twu_pdf.validate_twu_performance(rpba_combined_data(
            first_check="5.0", first_check_condition="CLOSED TIGHT", relief_valve="2.0",
            relief_valve_condition="OPENED", remarks="Assembly Failed")), "RPBA_CV2_FAIL")
        with self.assertRaises(TwuPdfError):
            twu_pdf.validate_twu_performance(rpba_combined_data(
                first_check="5.0", first_check_condition="CLOSED TIGHT"))

    def test_dcva_combined_exact_rendering_and_remark_precedence(self):
        for first, second, effective_first, effective_second in (
            ("0.6", "0.6", "0.6", "0.6"), ("-0.5", "0.6", "0", "0.6"),
            ("0.6", "-0.5", "0.6", "0"),
        ):
            for remark in ("", "   ", "Both checks leaked below minimum", "  CV1 and CV2 leaked  "):
                with self.subTest(first=first, second=second, remark=remark):
                    data = dcva_combined_data(first_check=first, second_check=second, remarks=remark)
                    before = vars(data).copy()
                    self.assertEqual(twu_pdf.validate_twu_performance(data), "DCVA_CV1_CV2_FAIL")
                    with patch("project_fred.twu_pdf._draw_check", wraps=twu_pdf._draw_check) as checks, patch(
                        "project_fred.twu_pdf._draw_text_box", wraps=twu_pdf._draw_text_box
                    ) as fields:
                        output = self.render(data)
                    self.assertEqual([call.args[1] for call in checks.call_args_list], [
                        twu_pdf.C[name] for name in (
                            "dcva", "reason_existing", "code_yes", "aux_no", "fail",
                            "initial_first_leaked", "initial_second_leaked", "gauge_potable",
                        )
                    ])
                    expected = remark if remark.strip() else "CV1 AND CV2 BELOW 1 PSI MINIMUM"
                    drawn = [(call.args[1], call.args[2]) for call in fields.call_args_list]
                    for name, value in (("initial_first", effective_first), ("initial_second", effective_second),
                                        ("repair_main", "None"), ("remarks_1", expected)):
                        self.assertIn((twu_pdf.R[name], value), drawn)
                    self.assertFalse(any(rect == twu_pdf.R["initial_relief"] for rect, _ in drawn))
                    self.assertFalse(any(250 <= rect[1] <= 328 for rect, _ in drawn))
                    self.assertNotIn("buffer", twu_pdf.R)
                    reader = PdfReader(output)
                    self.assertEqual(len(reader.pages), 1)
                    self.assertNotIn("/Annots", reader.pages[0])
                    self.assertNotIn("/AcroForm", reader.trailer["/Root"])
                    text = reader.pages[0].extract_text()
                    for value in (effective_first, effective_second, "None", expected.strip()):
                        self.assertIn(value, text)
                    if remark.strip():
                        self.assertNotIn("CV1 AND CV2 BELOW 1 PSI MINIMUM", text)
                    self.assertNotIn("-0.5", text)
                    self.assertEqual(vars(data), before)

    def test_dcva_combined_direct_rejections_and_isolated_classifications(self):
        changes = [{"outcome": "PASS", "passed": True}, {"outcome": "UATT", "passed": None}]
        for field, values in (
            ("first_check", ("1.0", "", "abc", "NaN", "sNaN", "Infinity", "-Infinity")),
            ("second_check", ("1.0", "", "abc", "NaN", "sNaN", "Infinity", "-Infinity")),
            ("first_check_condition", ("", "CLOSED TIGHT", 'SYN003')),
            ("second_check_condition", ("", "CLOSED TIGHT", 'SYN003')),
            ("relief_valve", ("0", "-0.5", "1.6", "DNO")),
            ("relief_valve_condition", ("OPENED", "DID NOT OPEN")),
            ("repairs_main", ("", "REPAIRED")),
            ("remarks", ("FAIL", "FAILED", "NONE", "N/A", "NA", "UNKNOWN", "123", "TWU CONF #123")),
        ):
            changes.extend({field: value} for value in values)
        for field in (
            "air_inlet_reading", "air_inlet_condition", "check_valve_reading", "check_valve_condition",
            "after_repair_date", "after_repair_time", "after_repair_first_check", "after_repair_second_check",
            "after_repair_relief_valve", "after_repair_air_inlet", "after_repair_check_valve",
        ):
            changes.append({field: "0"})
        for change in changes:
            with self.subTest(change=change):
                with self.assertRaises(TwuPdfError):
                    self.render(dcva_combined_data(**change))
        # At either passing boundary, retain the applicable isolated classification.
        self.assertEqual(twu_pdf.validate_twu_performance(dcva_combined_data(
            second_check="1.0", second_check_condition="CLOSED TIGHT")), "DCVA_CV1_FAIL")
        self.assertEqual(twu_pdf.validate_twu_performance(dcva_combined_data(
            first_check="1.0", first_check_condition="CLOSED TIGHT", remarks="CV2 leaked")), "DCVA_CV2_FAIL")


    def test_uatt_both_assemblies_exact_rendering_and_common_fields(self):
        for kind in ("RPBA", "DCVA"):
            with self.subTest(kind=kind):
                data = uatt_data(kind, remarks="  Assembly inaccessible: gate locked  ")
                before = vars(data).copy()
                self.assertEqual(twu_pdf.validate_twu_performance(data), "UATT")
                with patch("project_fred.twu_pdf._draw_check", wraps=twu_pdf._draw_check) as checks, patch(
                    "project_fred.twu_pdf._draw_text_box", wraps=twu_pdf._draw_text_box
                ) as fields:
                    output = self.render(data)
                self.assertEqual([call.args[1] for call in checks.call_args_list], [
                    twu_pdf.C[name] for name in (
                        kind.lower(), "reason_existing", "code_yes", "aux_no", "gauge_potable",
                    )
                ])
                drawn = [(call.args[1], call.args[2]) for call in fields.call_args_list]
                self.assertIn((twu_pdf.R["repair_main"], "None"), drawn)
                self.assertIn((twu_pdf.R["remarks_1"], data.remarks), drawn)
                for name in ("initial_first", "initial_second", "initial_relief"):
                    self.assertFalse(any(rect == twu_pdf.R[name] for rect, _ in drawn))
                self.assertFalse(any(250 <= rect[1] <= 328 for rect, _ in drawn))
                self.assertNotIn("buffer", twu_pdf.R)
                reader = PdfReader(output)
                self.assertEqual(len(reader.pages), 1)
                self.assertNotIn("/Annots", reader.pages[0])
                self.assertNotIn("/AcroForm", reader.trailer["/Root"])
                text = reader.pages[0].extract_text()
                for value in (data.remarks.strip(), "None", data.customer_name, data.service_address,
                              data.manufacturer, data.model, data.serial_number, data.size, data.initial_date,
                              data.initial_time, data.gauge_serial, data.tester_name):
                    self.assertIn(value, text)
                self.assertEqual(vars(data), before)

    def test_uatt_direct_validation_rejects_invented_or_contradictory_state(self):
        changes = [{"passed": True}, {"passed": False}, {"outcome": ""},
                   {"outcome": "PASS"}, {"outcome": "FAIL"}, {"outcome": "PASS/UATT"}]
        for reason in ("", "  ", "UATT", "UTT", "UNABLE TO TEST", "NONE", "N/A", "NA", "UNKNOWN",
                       "UATT.", "123", "TWU CONF #123"):
            changes.append({"remarks": reason})
        for field in (
            "first_check", "first_check_condition", "second_check", "second_check_condition",
            "relief_valve", "relief_valve_condition", "air_inlet_reading", "air_inlet_condition",
            "check_valve_reading", "check_valve_condition", "after_repair_date", "after_repair_time",
            "after_repair_first_check", "after_repair_second_check", "after_repair_relief_valve",
            "after_repair_air_inlet", "after_repair_check_valve",
        ):
            changes.append({field: "0"})
        changes.extend([{"repairs_main": "REPAIRED"}, {"repairs_main": ""}, {"assembly_type": "PVB"}])
        for kind in ("RPBA", "DCVA"):
            for change in changes:
                with self.subTest(kind=kind, change=change):
                    with self.assertRaises(TwuPdfError):
                        self.render(uatt_data(kind, **change))


    def test_numeric_rv_fail_exact_rendering_and_remarks(self):
        self.assertEqual(twu_pdf.R["initial_relief"], [326.16, 391.4, 346.32, 401.84])
        for rv, effective in (("1.6", "1.6"), ("1.9", "1.9"), ("-0.5", "0")):
            for remark in ("", "   ", "RV opened at 1.6 psi", "  RV opened below minimum  "):
                with self.subTest(rv=rv, remark=remark):
                    data = numeric_rv_fail_data(relief_valve=rv, remarks=remark)
                    before = vars(data).copy()
                    self.assertEqual(twu_pdf.validate_twu_performance(data), "RPBA_NUMERIC_RV_FAIL")
                    with patch("project_fred.twu_pdf._draw_check", wraps=twu_pdf._draw_check) as checks, patch(
                        "project_fred.twu_pdf._draw_text_box", wraps=twu_pdf._draw_text_box
                    ) as fields:
                        output = self.render(data)
                    self.assertEqual([call.args[1] for call in checks.call_args_list], [
                        twu_pdf.C[name] for name in (
                            "rpba", "reason_existing", "code_yes", "aux_no", "fail",
                            "initial_first_closed", "initial_second_closed", "gauge_potable",
                        )
                    ])
                    expected = remark if remark.strip() else "RELIEF VALVE BELOW 2 PSI MINIMUM"
                    drawn = [(call.args[1], call.args[2]) for call in fields.call_args_list]
                    for name, value in (("initial_first", "8.0"), ("initial_second", "1.6"),
                                        ("initial_relief", effective), ("repair_main", "None"),
                                        ("remarks_1", expected)):
                        self.assertIn((twu_pdf.R[name], value), drawn)
                    self.assertFalse(any(250 <= rect[1] <= 305 for rect, _ in drawn))
                    self.assertNotIn("buffer", twu_pdf.R)
                    reader = PdfReader(output)
                    self.assertEqual(len(reader.pages), 1)
                    self.assertNotIn("/AcroForm", reader.trailer["/Root"])
                    self.assertNotIn("/Annots", reader.pages[0])
                    text = reader.pages[0].extract_text()
                    for value in ("8.0", "1.6", effective, "None", expected.strip()):
                        self.assertIn(value, text)
                    if remark.strip():
                        self.assertNotIn("RELIEF VALVE BELOW 2 PSI MINIMUM", text)
                    self.assertNotIn("-0.5", text)
                    self.assertEqual(vars(data), before)

    def test_numeric_rv_fail_direct_rejections(self):
        changes = [{"passed": True}]
        for field, values in (
            ("first_check", ("4.9", "4.6", "", "abc", "NaN", "sNaN", "Infinity", "-Infinity")),
            ("second_check", ("0.9", "-0.5", "", "abc", "NaN", "Infinity")),
            ("relief_valve", ("2.0", "2.1", "", "abc", "NaN", "sNaN", "Infinity", "-Infinity", "DNO")),
            ("first_check_condition", ("", "LEAKED", 'SYN003')),
            ("second_check_condition", ("", "LEAKED", 'SYN003')),
            ("relief_valve_condition", ("", "DID NOT OPEN", 'SYN003')),
            ("repairs_main", ("", "REPAIRED")),
            ("remarks", ("FAIL", "FAILED", "NONE", "N/A", "NA", "UNKNOWN", "123", "TWU CONF #123")),
        ):
            changes.extend({field: value} for value in values)
        for field in (
            "air_inlet_reading", "air_inlet_condition", "check_valve_reading",
            "check_valve_condition", "after_repair_date", "after_repair_time",
            "after_repair_first_check", "after_repair_second_check",
            "after_repair_relief_valve", "after_repair_air_inlet", "after_repair_check_valve",
        ):
            changes.append({field: "UNAPPROVED"})
        for change in changes:
            with self.subTest(change=change):
                with self.assertRaises(TwuPdfError):
                    self.render(numeric_rv_fail_data(**change))

    def test_numeric_rv_difference_and_existing_pass_boundaries(self):
        # With CV1 >= 5 and RV < 2, the new isolated case always has difference > 3.
        self.assertEqual(twu_pdf.validate_twu_performance(numeric_rv_fail_data(
            first_check="5.0", relief_valve="1.9", second_check="1.0")), "RPBA_NUMERIC_RV_FAIL")
        # Exact difference 3.0 is reachable in existing PASS/CV2 behavior at RV 2.0.
        self.assertEqual(twu_pdf.validate_twu_performance(rpba_data(
            first_check="5.0", relief_valve="2.0", second_check="1.0")), "PASS")
        self.assertEqual(twu_pdf.validate_twu_performance(rpba_data(
            first_check="5.0", relief_valve="2.0", second_check="0.6",
            second_check_condition="LEAKED", passed=False, remarks="CV2 leaked")), "RPBA_CV2_FAIL")
        with self.assertRaises(TwuPdfError):
            twu_pdf.validate_twu_performance(rpba_data(first_check="5.0", relief_valve="2.1"))
        with self.assertRaises(TwuPdfError):
            twu_pdf.validate_twu_performance(numeric_rv_fail_data(first_check="4.5", relief_valve="1.6"))


    def test_dcva_cv1_exact_rendering_and_remark_precedence(self):
        self.assertEqual(twu_pdf.C["initial_first_leaked"],
                         [190.32, 365.28, 198.96, 374.16])
        for first, effective in (("0.6", "0.6"), ("0.9", "0.9"), ("-0.5", "0")):
            for remark in ("", "   ", "CV1 leaked during test", "  First check leaked  "):
                with self.subTest(first=first, remark=remark):
                    data = dcva_cv1_data(first_check=first, remarks=remark)
                    before = vars(data).copy()
                    self.assertEqual(twu_pdf.validate_twu_performance(data), "DCVA_CV1_FAIL")
                    with patch("project_fred.twu_pdf._draw_text_box",
                               wraps=twu_pdf._draw_text_box) as fields, patch(
                        "project_fred.twu_pdf._draw_check", wraps=twu_pdf._draw_check
                    ) as checks:
                        output = self.render(data)
                    self.assertEqual([call.args[1] for call in checks.call_args_list], [
                        twu_pdf.C[name] for name in (
                            "dcva", "reason_existing", "code_yes", "aux_no", "fail",
                            "initial_first_leaked", "initial_second_closed", "gauge_potable",
                        )
                    ])
                    drawn = [(call.args[1], call.args[2]) for call in fields.call_args_list]
                    expected = remark if remark.strip() else "CV1 BELOW 1 PSI MINIMUM"
                    self.assertIn((twu_pdf.R["initial_first"], effective), drawn)
                    self.assertIn((twu_pdf.R["initial_second"], "1.6"), drawn)
                    self.assertIn((twu_pdf.R["repair_main"], "None"), drawn)
                    self.assertIn((twu_pdf.R["remarks_1"], expected), drawn)
                    self.assertFalse(any(rect == twu_pdf.R["initial_relief"] for rect, _ in drawn))
                    self.assertFalse(any(250 <= rect[1] <= 305 for rect, _ in drawn))
                    self.assertNotIn("buffer", twu_pdf.R)
                    reader = PdfReader(output)
                    self.assertEqual(len(reader.pages), 1)
                    self.assertNotIn("/Annots", reader.pages[0])
                    self.assertNotIn("/AcroForm", reader.trailer["/Root"])
                    text = reader.pages[0].extract_text()
                    for value in (effective, "1.6", "None", expected.strip()):
                        self.assertIn(value, text)
                    if remark.strip():
                        self.assertNotIn("CV1 BELOW 1 PSI MINIMUM", text)
                    self.assertNotIn("-0.5", text)
                    self.assertEqual(vars(data), before)

    def test_dcva_cv1_direct_validation_rejects_unapproved_states(self):
        changes = [{"passed": True}]
        for field, values in (
            ("first_check", ("1.0", "", "abc", "NaN", "sNaN", "Infinity", "-Infinity")),
            ("second_check", ("0.9", "-0.5", "", "abc", "NaN", "sNaN", "Infinity", "-Infinity")),
            ("first_check_condition", ("", "CLOSED TIGHT", 'SYN003')),
            ("second_check_condition", ("", "LEAKED", 'SYN003')),
            ("relief_valve", ("0", "-0.5", "2.4", "DNO", 'SYN003')),
            ("relief_valve_condition", ("OPENED", "DID NOT OPEN", 'SYN003')),
            ("repairs_main", ("", "REPAIRED")),
            ("remarks", ("FAIL", "NONE", "N/A", "UNKNOWN", "123", "TWU CONF #123")),
        ):
            changes.extend({field: value} for value in values)
        for field in (
            "air_inlet_reading", "air_inlet_condition", "check_valve_reading",
            "check_valve_condition", "after_repair_date", "after_repair_time",
            "after_repair_first_check", "after_repair_second_check",
            "after_repair_relief_valve", "after_repair_air_inlet", "after_repair_check_valve",
        ):
            changes.append({field: "UNAPPROVED"})
        for change in changes:
            with self.subTest(change=change):
                with self.assertRaises(TwuPdfError):
                    self.render(dcva_cv1_data(**change))
        self.assertEqual(twu_pdf.validate_twu_performance(dcva_cv1_data(second_check="1.0")),
                         "DCVA_CV1_FAIL")


    def test_cv1_termination_direct_validation_and_boundaries(self):
        for first, second in (("3.2", "1.6"), ("4.9", "1.0"), ("-0.5", "1.6")):
            with self.subTest(first=first, second=second):
                data = cv1_termination_data(first_check=first, second_check=second)
                self.assertEqual(twu_pdf.validate_twu_performance(data),
                                 "RPBA_CV1_TERMINATION_FAIL")
                self.assertEqual(data.first_check, first)
        changes = [{"first_check": "5.0"}, {"passed": True}]
        for field, values in (
            ("relief_valve", ("0", "-0.5", "2.4", "DNO", 'SYN003')),
            ("relief_valve_condition", ("OPENED", "DID NOT OPEN")),
            ("second_check", ("0.9", "-0.5")),
            ("first_check_condition", ("", "CLOSED TIGHT")),
            ("second_check_condition", ("", "LEAKED")),
            ("remarks", ("FAIL", "FAILED", "NONE", "N/A", "NA", "UNKNOWN")),
            ("repairs_main", ("", "REPAIRED")),
        ):
            changes.extend({field: value} for value in values)
        for field in (
            "air_inlet_reading", "air_inlet_condition", "check_valve_reading",
            "check_valve_condition", "after_repair_date", "after_repair_time",
            "after_repair_first_check", "after_repair_second_check",
            "after_repair_relief_valve", "after_repair_air_inlet",
            "after_repair_check_valve",
        ):
            changes.append({field: "UNAPPROVED"})
        for field in ("first_check", "second_check"):
            changes.extend({field: value} for value in (
                "", "abc", "NaN", "sNaN", "Infinity", "-Infinity",
            ))
        for change in changes:
            with self.subTest(change=change):
                with self.assertRaises(TwuPdfError):
                    self.render(cv1_termination_data(**change))

    def test_cv1_termination_exact_flattened_rendering(self):
        self.assertEqual(twu_pdf.C["initial_first_leaked"],
                         [190.32, 365.28, 198.96, 374.16])
        for first, effective in (("3.2", "3.2"), ("-0.5", "0")):
            with self.subTest(first=first):
                data = cv1_termination_data(first_check=first)
                before = vars(data).copy()
                with patch("project_fred.twu_pdf._draw_text_box",
                           wraps=twu_pdf._draw_text_box) as text_drawn, patch(
                    "project_fred.twu_pdf._draw_check", wraps=twu_pdf._draw_check
                ) as checks:
                    output = self.render(data)
                self.assertEqual([call.args[1] for call in checks.call_args_list], [
                    twu_pdf.C[name] for name in (
                        "rpba", "reason_existing", "code_yes", "aux_no", "fail",
                        "initial_first_leaked", "initial_second_closed", "gauge_potable",
                    )
                ])
                drawn = [(call.args[1], call.args[2]) for call in text_drawn.call_args_list]
                self.assertIn((twu_pdf.R["initial_first"], effective), drawn)
                self.assertIn((twu_pdf.R["initial_second"], "1.6"), drawn)
                self.assertIn((twu_pdf.R["repair_main"], "None"), drawn)
                self.assertIn((twu_pdf.R["remarks_1"], "CV1 BELOW 5 PSI MINIMUM"), drawn)
                self.assertFalse(any(rect == twu_pdf.R["initial_relief"] for rect, _ in drawn))
                self.assertFalse(any(250 <= rect[1] <= 305 for rect, _ in drawn))
                self.assertNotIn("buffer", twu_pdf.R)
                reader = PdfReader(output)
                self.assertEqual(len(reader.pages), 1)
                self.assertFalse(reader.pages[0].get("/Annots"))
                self.assertNotIn("/AcroForm", reader.trailer["/Root"])
                text = reader.pages[0].extract_text()
                for value in (effective, "1.6", "None", "CV1 BELOW 5 PSI MINIMUM"):
                    self.assertIn(value, text)
                self.assertNotIn("DNO", text)
                self.assertNotIn("-0.5", text)
                self.assertEqual(vars(data), before)


    def render(self, data):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)

        root = Path(temp.name)
        blank = root / "blank.pdf"
        output = root / "report.pdf"

        make_blank(blank)

        render_twu_report(
            blank_path=blank,
            output_path=output,
            data=data,
        )

        return output


    def checked_rectangles(self, data):
        original = twu_pdf._draw_check

        with patch(
            "project_fred.twu_pdf._draw_check",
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
            'Example Site 21',
            text,
        )
        self.assertIn("C300", text)
        self.assertIn('SYN025', text)
        self.assertIn("2.8", text)
        self.assertIn("3.8", text)


    def test_company_address_supports_two_lines(self):
        output = self.render(
            dcva_data(
                company_address=(
                    '113 Example St\n'
                    'Example City 01, AR 00000'
                )
            )
        )

        text = (
            PdfReader(output)
            .pages[0]
            .extract_text()
        )

        self.assertIn(
            '113 Example St',
            text,
        )
        self.assertIn(
            'Example City 01, AR 00000',
            text,
        )


    def test_rpba_pass_renders_relief_valve(self):
        output = self.render(
            rpba_data()
        )

        text = (
            PdfReader(output)
            .pages[0]
            .extract_text()
        )

        self.assertIn("9.4", text)
        self.assertIn("1.8", text)
        self.assertIn("2.4", text)


    def test_annual_maps_to_existing(self):
        rects = self.checked_rectangles(
            dcva_data(
                reason_for_test="ANNUAL"
            )
        )

        self.assertIn(
            twu_pdf.C["reason_existing"],
            rects,
        )


    def test_installation_questions_are_required(self):
        with self.assertRaises(
            TwuPdfError
        ):
            self.render(
                dcva_data(
                    code_compliant=None
                )
            )

        with self.assertRaises(
            TwuPdfError
        ):
            self.render(
                dcva_data(
                    auxiliary_supply=None
                )
            )


    def test_rpba_requires_relief_valve(self):
        with self.assertRaises(
            TwuPdfError
        ):
            self.render(
                rpba_data(
                    relief_valve=None
                )
            )


    def test_detector_assembly_stops_until_mapped(self):
        with self.assertRaises(
            TwuPdfError
        ):
            self.render(
                dcva_data(
                    assembly_type="DCVA-D"
                )
            )


    def test_pvb_stops_until_mapped(self):
        with self.assertRaises(
            TwuPdfError
        ):
            self.render(
                dcva_data(
                    assembly_type="PVB"
                )
            )


    def test_fail_rendering_stops_until_mapped(self):
        with self.assertRaises(
            TwuPdfError
        ):
            self.render(
                dcva_data(
                    passed=False
                )
            )

    def test_dcva_cv2_fail_renders_only_approved_checks_and_readings(self):
        report = dcva_data(
            passed=False, first_check="3.0", second_check="0",
            second_check_condition="LEAKED",
            remarks="NO PRESSURE READING CV2",
        )
        rects = self.checked_rectangles(report)
        self.assertIn(twu_pdf.C["fail"], rects)
        self.assertIn(twu_pdf.C["initial_first_closed"], rects)
        self.assertIn(twu_pdf.C["initial_second_leaked"], rects)
        self.assertNotIn(twu_pdf.C["pass"], rects)
        self.assertNotIn(twu_pdf.C["initial_second_closed"], rects)

        text = PdfReader(self.render(report)).pages[0].extract_text()
        self.assertIn("3.0", text)
        self.assertIn("NO PRESSURE READING CV2", text)

    def test_rpba_cv2_fail_renders_supplied_values(self):
        report = rpba_data(
            passed=False, first_check="9.0", relief_valve="3.0",
            second_check="0.6", second_check_condition="LEAKED",
            remarks="CV2 failed to hold required pressure",
        )
        rects = self.checked_rectangles(report)
        self.assertIn(twu_pdf.C["rpba"], rects)
        self.assertIn(twu_pdf.C["fail"], rects)
        self.assertIn(twu_pdf.C["initial_second_leaked"], rects)
        self.assertNotIn(twu_pdf.C["pass"], rects)

        text = PdfReader(self.render(report)).pages[0].extract_text()
        for value in ("9.0", "3.0", "0.6", "CV2 failed to hold required pressure"):
            self.assertIn(value, text)

    def test_dno_cases_render_reference_checks_and_blank_numeric_relief(self):
        for second, condition, second_box in (
            ("1.6", "CLOSED TIGHT", "initial_second_closed"),
            ("0.6", "LEAKED", "initial_second_leaked"),
        ):
            with self.subTest(second=second):
                report = rpba_data(
                    passed=False, first_check="8.0", second_check=second,
                    second_check_condition=condition, relief_valve="DNO",
                    relief_valve_condition="", remarks="Relief Valve did not open",
                )
                rects = self.checked_rectangles(report)
                for box in ("rpba", "fail", "initial_first_closed",
                            second_box, "initial_relief_dno"):
                    self.assertIn(twu_pdf.C[box], rects)
                other_box = ("initial_second_leaked" if second_box == "initial_second_closed"
                             else "initial_second_closed")
                self.assertNotIn(twu_pdf.C[other_box], rects)
                self.assertNotIn([190.32, 365.28, 198.96, 374.16], rects)
                self.assertNotIn(twu_pdf.C["pass"], rects)
                with patch("project_fred.twu_pdf._draw_text_box",
                           wraps=twu_pdf._draw_text_box) as drawn:
                    output = self.render(report)
                relief_values = [call.args[2] for call in drawn.call_args_list
                                 if call.args[1] == twu_pdf.R["initial_relief"]]
                self.assertEqual(relief_values, [])
                self.assertNotIn("buffer", twu_pdf.R)
                text = PdfReader(output).pages[0].extract_text()
                for value in ("8.0", second, "Relief Valve did not open", "None"):
                    self.assertIn(value, text)
                self.assertEqual(report.relief_valve, "DNO")

    def test_direct_dno_render_rejects_cv1_failure_and_conflicts(self):
        for report in (
            rpba_data(passed=False, first_check="4.9", relief_valve="DNO",
                      relief_valve_condition="", remarks="CV1 failed"),
            rpba_data(passed=False, relief_valve="DNO",
                      relief_valve_condition="OPENED", remarks="RV did not open"),
            rpba_data(passed=False, relief_valve="DNO",
                      relief_valve_condition="", remarks=""),
        ):
            with self.subTest(report=report):
                with self.assertRaises(TwuPdfError):
                    self.render(report)

    def test_negative_cv2_renders_as_zero_without_mutating_report(self):
        for report in (
            dcva_data(passed=False, second_check="-0.1",
                      second_check_condition="LEAKED", remarks="CV2 leaked"),
            rpba_data(passed=False, second_check="-0.5",
                      second_check_condition="LEAKED", remarks="CV2 leaked"),
        ):
            with self.subTest(assembly=report.assembly_type):
                original = report.second_check
                with patch("project_fred.twu_pdf._draw_text_box",
                           wraps=twu_pdf._draw_text_box) as drawn:
                    output = self.render(report)
                second_values = [call.args[2] for call in drawn.call_args_list
                                 if call.args[1] == twu_pdf.R["initial_second"]]
                self.assertEqual(second_values, ["0"])
                text = PdfReader(output).pages[0].extract_text()
                self.assertIn("0", text)
                self.assertNotIn(original, text)
                self.assertEqual(report.second_check, original)

    def test_direct_render_rejects_unsupported_fail_and_nonfinite_pass(self):
        for report in (
            dcva_data(passed=False, first_check="0.5", second_check="0",
                      second_check_condition="LEAKED", remarks="CV1 and CV2 failed"),
            rpba_data(passed=False, first_check="4.9", second_check="0.6",
                      second_check_condition="LEAKED", relief_valve="1.0",
                      remarks="CV1, RV and CV2 failed"),
            dcva_data(second_check="NaN"),
            rpba_data(relief_valve="Infinity"),
        ):
            with self.subTest(report=report):
                with self.assertRaises(TwuPdfError):
                    self.render(report)


if __name__ == "__main__":
    unittest.main()
