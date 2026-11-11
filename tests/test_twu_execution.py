# All populated identities and identifiers in these fixtures are synthetic.
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pypdf import PdfReader
from reportlab.pdfgen import canvas

from project_fred.twu_execution import (
    TwuProductionExecutionError,
    execute_twu_production,
)


SAMPLE_TWU = """
Example City 06 BACKFLOW REPORT DATA
Municipality: TWU

Customer / Name of PWS: Example Site 20
Service Address Line 1: 112 Example St
Service Address Line 2: Example City 06, AR 00000
Test Date: 08/29/2026
Reason for Test: ANNUAL
Gauge Use: POTABLE
Gauge Make / Model: WILKINS TK-9A
Gauge Serial Number: G00001
Gauge Accuracy Date: 02/17/2026

ASSEMBLY 1

Assembly Type: RPBA
Manufacturer: WILKINS
Model Number: 975XL
Size: 2"
Serial Number: SYN026
Assembly Location: RISER ROOM
Assembly Serves: DOMESTIC
Installed According to Manufacturer Recommendations and Local Codes: YES
Installed on Non-Potable or Auxiliary Water Supply: NO
Test Date: 08/29/2026
Test Time: 1130
First Check Reading: 9.4
First Check Condition: CLOSED TIGHT
Second Check Reading: 1.8
Second Check Condition: CLOSED TIGHT
Relief Valve Reading: 2.4
Relief Valve Condition: OPENED
Repairs Made and Materials Used: NONE
REMARKS: NORTH RISER
TEST RESULT: PASS

ASSEMBLY 2

Assembly Type: DCVA
Manufacturer: AMES
Model Number: C300
Size: 4"
Serial Number: SYN027
Assembly Location: PUMP ROOM
Assembly Serves: FIRE
Installed According to Manufacturer Recommendations and Local Codes: YES
Installed on Non-Potable or Auxiliary Water Supply: NO
Test Date: 08/29/2026
Test Time: 1145
First Check Reading: 2.8
First Check Condition: CLOSED TIGHT
Second Check Reading: 3.8
Second Check Condition: CLOSED TIGHT
Relief Valve Reading:
Relief Valve Condition:
Repairs Made and Materials Used: NONE
REMARKS:
TEST RESULT: PASS

TESTER INFORMATION

Company Name: Example Co 01
Company Address Line 1: 113 Example St
Company Address Line 2: Example City 01, AR 00000
Company Phone: 202-555-0101
Licensed Tester: Test Tech 01
Tester License: T01
"""


def make_blank(path):
    c = canvas.Canvas(
        str(path),
        pagesize=(612, 792),
    )
    c.showPage()
    c.save()


def cv1_termination_text(mixed=False):
    text = SAMPLE_TWU.replace(
        "First Check Reading: 9.4\nFirst Check Condition: CLOSED TIGHT",
        "First Check Reading: 3.2\nFirst Check Condition: LEAKED",
    ).replace("Second Check Reading: 1.8", "Second Check Reading: 1.6").replace(
        "Relief Valve Reading: 2.4\nRelief Valve Condition: OPENED",
        "Relief Valve Reading:\nRelief Valve Condition:",
    ).replace("REMARKS: NORTH RISER\nTEST RESULT: PASS",
              "REMARKS: CV1 BELOW 5 PSI MINIMUM\nTEST RESULT: FAIL")
    if not mixed:
        text = text.split("ASSEMBLY 2")[0] + "TESTER INFORMATION" + text.split("TESTER INFORMATION")[1]
    return text


def dcva_cv1_text(mixed=False, remark=""):
    text = SAMPLE_TWU.replace(
        "First Check Reading: 2.8\nFirst Check Condition: CLOSED TIGHT",
        "First Check Reading: 0.6\nFirst Check Condition: LEAKED",
    ).replace("Second Check Reading: 3.8", "Second Check Reading: 1.6").replace(
        "REMARKS:\nTEST RESULT: PASS", f"REMARKS: {remark}\nTEST RESULT: FAIL",
    )
    if not mixed:
        common, rest = text.split("ASSEMBLY 1", 1)
        assembly = rest.split("ASSEMBLY 2", 1)[1]
        text = common + "ASSEMBLY 1" + assembly
    return text


def numeric_rv_fail_text(mixed=False, remark=""):
    text = SAMPLE_TWU.replace("First Check Reading: 9.4", "First Check Reading: 8.0").replace(
        "Second Check Reading: 1.8", "Second Check Reading: 1.6",
    ).replace("Relief Valve Reading: 2.4", "Relief Valve Reading: 1.6").replace(
        "REMARKS: NORTH RISER\nTEST RESULT: PASS", f"REMARKS: {remark}\nTEST RESULT: FAIL",
    )
    if not mixed:
        text = text.split("ASSEMBLY 2")[0] + "TESTER INFORMATION" + text.split("TESTER INFORMATION")[1]
    return text


def uatt_text(kind="RPBA", alias="UATT", reason="Assembly winterized", mixed=False):
    common, assemblies = SAMPLE_TWU.split("ASSEMBLY 1", 1)
    rpba, rest = assemblies.split("ASSEMBLY 2", 1)
    dcva, tester = rest.split("TESTER INFORMATION", 1)
    block = rpba if kind == "RPBA" else dcva
    hydraulic = {"First Check Reading", "First Check Condition", "Second Check Reading",
                 "Second Check Condition", "Relief Valve Reading", "Relief Valve Condition"}
    lines = []
    for line in block.splitlines():
        label = line.split(":", 1)[0]
        if label in hydraulic:
            line = label + ":"
        elif label == "REMARKS":
            line = "REMARKS: " + reason
        elif label == "TEST RESULT":
            line = "TEST RESULT: " + alias
        lines.append(line)
    text = common + "ASSEMBLY 1" + "\n".join(lines) + "\n"
    if mixed:
        failing = dcva.replace("Second Check Reading: 3.8", "Second Check Reading: 0.6").replace(
            "Second Check Condition: CLOSED TIGHT", "Second Check Condition: LEAKED",
        ).replace("REMARKS:", "REMARKS: CV2 leaked").replace("TEST RESULT: PASS", "TEST RESULT: FAIL")
        text += "ASSEMBLY 2" + failing + "ASSEMBLY 3" + rpba
    return text + "TESTER INFORMATION" + tester


def dcva_combined_text(mixed=False, remark=""):
    text = dcva_cv1_text(mixed=mixed, remark=remark).replace(
        "Second Check Reading: 1.6\nSecond Check Condition: CLOSED TIGHT",
        "Second Check Reading: 0.6\nSecond Check Condition: LEAKED",
    )
    if mixed:
        common, assemblies = text.split("ASSEMBLY 1", 1)
        rpba, rest = assemblies.split("ASSEMBLY 2", 1)
        dcva, tester = rest.split("TESTER INFORMATION", 1)
        text = common + "ASSEMBLY 1" + dcva + "ASSEMBLY 2" + rpba + "TESTER INFORMATION" + tester
    return text


def numeric_rv_cv2_fail_text(mixed=False, remark=""):
    return numeric_rv_fail_text(mixed=mixed, remark=remark).replace(
        "Second Check Reading: 1.6\nSecond Check Condition: CLOSED TIGHT",
        "Second Check Reading: 0.6\nSecond Check Condition: LEAKED",
    )


def rpba_combined_text(mixed=False, remark=""):
    return cv1_termination_text(mixed=mixed).replace(
        "Second Check Reading: 1.6\nSecond Check Condition: CLOSED TIGHT",
        "Second Check Reading: 0.6\nSecond Check Condition: LEAKED",
    ).replace("REMARKS: CV1 BELOW 5 PSI MINIMUM", f"REMARKS: {remark}")


def pressure_difference_text(mixed=False, remark="", first="5.0", rv="2.1"):
    return numeric_rv_fail_text(mixed=mixed, remark=remark).replace(
        "First Check Reading: 8.0", f"First Check Reading: {first}",
    ).replace("Relief Valve Reading: 1.6", f"Relief Valve Reading: {rv}")


class TwuExecutionTests(unittest.TestCase):

    def official_unused_sections(self, first):
        """Synthetic unused blocks; no official form is read or distributed."""
        fixture = Path(__file__).parent / "fixtures" / "twu_unused_assembly.txt"
        block = fixture.read_text(encoding="utf-8")
        return "".join(block.replace("{number}", str(number)) for number in range(first, 4))

    def test_completed_assemblies_with_untouched_synthetic_sections(self):
        for completed in (1, 2):
            with self.subTest(completed=completed):
                _, blank, output = self.make_workspace()
                common_and_assemblies, tester = SAMPLE_TWU.split("TESTER INFORMATION", 1)
                if completed == 1:
                    common_and_assemblies = common_and_assemblies.split("ASSEMBLY 2", 1)[0]
                text = common_and_assemblies + self.official_unused_sections(completed + 1) + "TESTER INFORMATION" + tester
                results = execute_twu_production(text, blank, output)
                self.assertEqual(len(results), completed)
                self.assertEqual([r.filename for r in results], [
                    'Example Site 20 DOM 82926.pdf', 'Example Site 20 FIRE 82926.pdf'][:completed])

    def test_all_unused_and_partial_blocks_block_production(self):
        for extra in (self.official_unused_sections(1), "ASSEMBLY 1\n",
                      "ASSEMBLY 1\nRepairs Made and Materials Used: NONE\n",
                      "ASSEMBLY 1\nSerial Number: ACTUAL\n", "ASSEMBLY 1\nFirst Check Reading: 0\n",
                      "ASSEMBLY 1\nTest Date: 08/30/2026\n", "ASSEMBLY 1\nREMARKS: Site locked\n",
                      "ASSEMBLY 1\nRetest Condition: LEAKED\n",
                      "ASSEMBLY 1\nSerial Number: A\nSerial Number: B\n"):
            with self.subTest(extra=extra):
                _, blank, output = self.make_workspace()
                common = SAMPLE_TWU.split("ASSEMBLY 1", 1)[0]
                tester = "TESTER INFORMATION" + SAMPLE_TWU.split("TESTER INFORMATION", 1)[1]
                with patch("project_fred.twu_execution.render_twu_report") as render:
                    with self.assertRaises(TwuProductionExecutionError):
                        execute_twu_production(common + extra + tester, blank, output)
                    render.assert_not_called()
                self.assertFalse(output.exists())

    def test_date_conflict_blocks_mixed_jobs_before_render(self):
        for base in (SAMPLE_TWU, cv1_termination_text(mixed=True), uatt_text(mixed=True)):
            with self.subTest(base=base):
                _, blank, output = self.make_workspace()
                before, after = base.split("ASSEMBLY 2", 1)
                text = before + "ASSEMBLY 2" + after.replace("Test Date: 08/29/2026", "Test Date: 08/30/2026", 1)
                with patch("project_fred.twu_execution.render_twu_report") as render:
                    with self.assertRaisesRegex(TwuProductionExecutionError, "Test Date"):
                        execute_twu_production(text, blank, output)
                    render.assert_not_called()
                self.assertFalse(output.exists())

    def test_blank_and_equivalent_assembly_dates_preserve_filenames(self):
        for date in ("", "8/29/26", "08/29/2026"):
            with self.subTest(date=date):
                _, blank, output = self.make_workspace()
                common, rest = SAMPLE_TWU.split("ASSEMBLY 1", 1)
                text = common + "ASSEMBLY 1" + rest.replace("Test Date: 08/29/2026", "Test Date: " + date)
                results = execute_twu_production(text, blank, output)
                self.assertEqual([r.filename for r in results], [
                    'Example Site 20 DOM 82926.pdf', 'Example Site 20 FIRE 82926.pdf'])
                expected = date or "08/29/2026"
                for result in results:
                    self.assertIn(expected, PdfReader(result.output_path).pages[0].extract_text())

    def test_status_only_uatt_blocks_whole_job(self):
        for kind in ("RPBA", "DCVA"):
            for reason in ("Assembly Passed", "PASS / FAIL", "PASS", "FAIL", "FAILED",
                           "NONE", "N/A", "NA", "UNKNOWN", "", "TWU CONF #123"):
                with self.subTest(kind=kind, reason=reason):
                    _, blank, output = self.make_workspace()
                    text = uatt_text(kind, reason=reason, mixed=True)
                    with patch("project_fred.twu_execution.render_twu_report") as render:
                        with self.assertRaises(TwuProductionExecutionError):
                            execute_twu_production(text, blank, output)
                        render.assert_not_called()
                    self.assertFalse(output.exists())

    def test_factual_uatt_reasons_reach_pdf_verbatim_for_both_assemblies(self):
        for kind in ("RPBA", "DCVA"):
            for reason in ("Assembly winterized", "Water supply shut off",
                           "Test cocks inaccessible", "Unable to access assembly"):
                with self.subTest(kind=kind, reason=reason):
                    _, blank, output = self.make_workspace()
                    supplied = "  " + reason + "  "
                    results = execute_twu_production(uatt_text(kind, reason=supplied), blank, output)
                    page = PdfReader(results[0].output_path).pages[0]
                    drawn = [str(args[0]) for args, op in page.get_contents().operations if op == b"Tj"]
                    self.assertIn(supplied, drawn)

    def test_blank_cv2_fail_remark_does_not_gain_unauthorized_fallback(self):
        text = SAMPLE_TWU.replace("Second Check Reading: 1.8", "Second Check Reading: 0.6").replace(
            "Second Check Condition: CLOSED TIGHT", "Second Check Condition: LEAKED", 1).replace(
            "TEST RESULT: PASS", "TEST RESULT: FAIL", 1)
        for remark in ("", "   "):
            with self.subTest(remark=remark):
                _, blank, output = self.make_workspace()
                source = text.replace("REMARKS: NORTH RISER", "REMARKS: " + remark)
                with patch("project_fred.twu_execution.render_twu_report") as render:
                    with self.assertRaises(TwuProductionExecutionError):
                        execute_twu_production(source, blank, output)
                    render.assert_not_called()
                self.assertFalse(output.exists())

    def test_fail_remark_spacing_reaches_pdf_without_source_mutation(self):
        from copy import deepcopy
        from project_fred.twu_parser import parse_twu
        from project_fred.twu_adapter import adapt_twu
        for factory in (dcva_cv1_text, numeric_rv_fail_text, numeric_rv_cv2_fail_text,
                        rpba_combined_text, dcva_combined_text, pressure_difference_text):
            for remark in ("  Valve leaked", "Valve leaked  ", "  Valve leaked  "):
                with self.subTest(factory=factory.__name__, remark=remark):
                    _, blank, output = self.make_workspace()
                    text = factory(remark=remark)
                    captured = []

                    def capture_parse(value):
                        source = parse_twu(value)
                        captured.append((source, deepcopy(source)))
                        return source

                    def capture_adapt(source):
                        reports = adapt_twu(source)
                        captured.append((reports, deepcopy(reports)))
                        return reports

                    with patch("project_fred.twu_execution.parse_twu", side_effect=capture_parse), \
                            patch("project_fred.twu_execution.adapt_twu", side_effect=capture_adapt):
                        results = execute_twu_production(text, blank, output)
                    self.assertEqual(captured[0][0].assemblies[0].remarks, remark)
                    self.assertEqual(captured[1][0][0].remarks, remark)
                    for actual, before in captured:
                        self.assertEqual(actual, before)
                    page = PdfReader(results[0].output_path).pages[0]
                    drawn = [str(args[0]) for args, op in page.get_contents().operations if op == b"Tj"]
                    self.assertIn(remark, drawn)

    def test_blank_fail_remarks_keep_existing_fallbacks(self):
        cases = ((dcva_cv1_text, "CV1 BELOW 1 PSI MINIMUM"),
                 (numeric_rv_fail_text, "RELIEF VALVE BELOW 2 PSI MINIMUM"),
                 (numeric_rv_cv2_fail_text, "CV2 BELOW 1 PSI MINIMUM; RELIEF VALVE BELOW 2 PSI MINIMUM"),
                 (rpba_combined_text, "CV1 BELOW 5 PSI MINIMUM; CV2 BELOW 1 PSI MINIMUM"),
                 (dcva_combined_text, "CV1 AND CV2 BELOW 1 PSI MINIMUM"),
                 (pressure_difference_text, "CV1 TO RELIEF VALVE DIFFERENTIAL 2.9 PSI - BELOW 3 PSI MINIMUM"))
        for factory, expected in cases:
            for remark in ("", "   "):
                with self.subTest(factory=factory.__name__, remark=remark):
                    _, blank, output = self.make_workspace()
                    results = execute_twu_production(factory(remark=remark), blank, output)
                    self.assertIn(expected, PdfReader(results[0].output_path).pages[0].extract_text())

    def test_invalid_nonblank_fail_remark_blocks_release(self):
        for remark in ("NONE", "FAIL", "UNKNOWN", "TWU CONF #123"):
            with self.subTest(remark=remark):
                _, blank, output = self.make_workspace()
                with patch("project_fred.twu_execution.render_twu_report") as render:
                    with self.assertRaises(TwuProductionExecutionError):
                        execute_twu_production(numeric_rv_fail_text(mixed=True, remark=remark), blank, output)
                    render.assert_not_called()
                self.assertFalse(output.exists())

    def test_source_integrity_errors_block_whole_job_before_render(self):
        invalid_lines = ("Air Inlet Reading: 0", "Check Valve Condition: HELD",
                         "After-Repair First Check: 2.8", "Retest Condition: LEAKED",
                         "First Check Pressure: 0", "First Check Reading: 99.9",
                         "Second Check Reading: 0.6", "Relief Valve Reading: 1.6",
                         "First Check Condition: OPENED", 'Serial Number: SYN003',
                         'REMARKS: SYN003 REMARK', "TEST RESULT: UATT")
        for base in (SAMPLE_TWU, dcva_cv1_text(mixed=True)):
            for line in invalid_lines:
                with self.subTest(line=line, failing_job=base != SAMPLE_TWU):
                    _, blank, output = self.make_workspace()
                    output.mkdir()
                    existing = output / "customer.pdf"
                    existing.write_bytes(b"original")
                    text = base.replace("TESTER INFORMATION", line + "\nTESTER INFORMATION")
                    with patch("project_fred.twu_execution.render_twu_report") as render:
                        with self.assertRaisesRegex(TwuProductionExecutionError, "conflicting|not approved|unsupported"):
                            execute_twu_production(text, blank, output)
                        render.assert_not_called()
                    self.assertEqual(list(output.iterdir()), [existing])
                    self.assertEqual(existing.read_bytes(), b"original")

    def test_pressure_difference_end_to_end_with_dynamic_or_supplied_remark(self):
        for first, rv, difference in (("5.0", "2.1", "2.9"), ("5.0", "2.5", "2.5")):
            for remark in ("", "Assembly Failed", "Differential below minimum"):
                with self.subTest(first=first, rv=rv, remark=remark):
                    _, blank, output = self.make_workspace()
                    results = execute_twu_production(
                        pressure_difference_text(remark=remark, first=first, rv=rv), blank, output)
                    self.assertEqual(len(results), 1)
                    self.assertEqual(results[0].filename, 'Example Site 20 DOM 82926.pdf')
                    reader = PdfReader(results[0].output_path)
                    self.assertEqual(len(reader.pages), 1)
                    self.assertNotIn("/Annots", reader.pages[0])
                    self.assertNotIn("/AcroForm", reader.trailer["/Root"])
                    text = reader.pages[0].extract_text()
                    expected = remark or (
                        f"CV1 TO RELIEF VALVE DIFFERENTIAL {difference} PSI - BELOW 3 PSI MINIMUM"
                    )
                    for value in (first, "1.6", rv, "None", expected):
                        self.assertIn(value, text)
                    self.assertNotIn("buffer", text.lower())
                    if remark:
                        self.assertNotIn("CV1 TO RELIEF VALVE DIFFERENTIAL", text)

    def test_pressure_difference_mixed_pass_fail_uatt_release(self):
        _, blank, output = self.make_workspace()
        text, tester = uatt_text(mixed=True).split("TESTER INFORMATION", 1)
        block = pressure_difference_text().split("ASSEMBLY 1", 1)[1].split("TESTER INFORMATION", 1)[0]
        text += "ASSEMBLY 4" + block + "TESTER INFORMATION" + tester
        results = execute_twu_production(text, blank, output)
        self.assertEqual(len(results), 4)
        texts = [PdfReader(r.output_path).pages[0].extract_text() for r in results]
        for value, rendered in zip(("Assembly winterized", "CV2 leaked", "9.4",
                                   "CV1 TO RELIEF VALVE DIFFERENTIAL 2.9 PSI - BELOW 3 PSI MINIMUM"), texts):
            self.assertIn(value, rendered)

    def test_invalid_pressure_difference_blocks_mixed_job_before_render(self):
        for old, new in (
            ("First Check Reading: 5.0", "First Check Reading: 4.9"),
            ("First Check Condition: CLOSED TIGHT", "First Check Condition: LEAKED"),
            ("Second Check Condition: CLOSED TIGHT", "Second Check Condition: LEAKED"),
            ("Second Check Reading: 1.6", "Second Check Reading: 0.6"),
            ("Relief Valve Reading: 2.1", "Relief Valve Reading:"),
            ("Relief Valve Reading: 2.1", "Relief Valve Reading: DNO"),
            ("Relief Valve Reading: 2.1", "Relief Valve Reading: 2.0"),
            ("Relief Valve Condition: OPENED", "Relief Valve Condition: DID NOT OPEN"),
            ("TEST RESULT: FAIL", "TEST RESULT: PASS"),
            ("TEST RESULT: FAIL", "TEST RESULT: UATT"),
            ("REMARKS: \n", "REMARKS: UNKNOWN\n"),
            ("Repairs Made and Materials Used: NONE", "Repairs Made and Materials Used: REPAIRED"),
            ("REMARKS:", "After-Repair First Check: 8.0\nREMARKS:"),
            ("REMARKS:", "Air Inlet Reading: 0\nREMARKS:"),
        ):
            with self.subTest(new=new):
                _, blank, output = self.make_workspace()
                text = pressure_difference_text(mixed=True).replace(old, new, 1)
                with patch("project_fred.twu_execution.render_twu_report") as render:
                    with self.assertRaises(TwuProductionExecutionError):
                        execute_twu_production(text, blank, output)
                    render.assert_not_called()
                self.assertFalse(output.exists())

    def test_pressure_difference_release_protections(self):
        from project_fred.twu_pdf import TwuPdfError, render_twu_report

        _, blank, output = self.make_workspace()
        results = execute_twu_production(pressure_difference_text(), blank, output)
        before = results[0].output_path.read_bytes()
        with self.assertRaises(TwuProductionExecutionError):
            execute_twu_production(pressure_difference_text(), blank, output)
        self.assertEqual(results[0].output_path.read_bytes(), before)
        _, blank, output = self.make_workspace()

        def render_then_fail(*, blank_path, output_path, data):
            if data.assembly_type == "DCVA":
                raise TwuPdfError("Simulated later render failure")
            return render_twu_report(blank_path, output_path, data)

        with patch("project_fred.twu_execution.render_twu_report", side_effect=render_then_fail):
            with self.assertRaises(TwuProductionExecutionError):
                execute_twu_production(pressure_difference_text(mixed=True), blank, output)
        self.assertEqual(list(output.iterdir()), [])

    def test_rpba_combined_end_to_end_with_supplied_or_fallback_remark(self):
        for remark in ("", "Assembly Failed", "Both checks leaked", "CV1 and CV2 failed"):
            with self.subTest(remark=remark):
                _, blank, output = self.make_workspace()
                results = execute_twu_production(rpba_combined_text(remark=remark), blank, output)
                self.assertEqual(len(results), 1)
                self.assertEqual(results[0].filename, 'Example Site 20 DOM 82926.pdf')
                reader = PdfReader(results[0].output_path)
                self.assertEqual(len(reader.pages), 1)
                self.assertNotIn("/Annots", reader.pages[0])
                self.assertNotIn("/AcroForm", reader.trailer["/Root"])
                text = reader.pages[0].extract_text()
                for value in ("3.2", "0.6", "None", remark or
                              "CV1 BELOW 5 PSI MINIMUM; CV2 BELOW 1 PSI MINIMUM"):
                    self.assertIn(value, text)
                if remark:
                    self.assertNotIn("CV1 BELOW 5 PSI MINIMUM; CV2 BELOW 1 PSI MINIMUM", text)

    def test_rpba_combined_mixed_pass_fail_uatt_release(self):
        _, blank, output = self.make_workspace()
        text, tester = uatt_text(mixed=True).split("TESTER INFORMATION", 1)
        combined = rpba_combined_text().split("ASSEMBLY 1", 1)[1].split("TESTER INFORMATION", 1)[0]
        text += "ASSEMBLY 4" + combined + "TESTER INFORMATION" + tester
        results = execute_twu_production(text, blank, output)
        self.assertEqual(len(results), 4)
        texts = [PdfReader(r.output_path).pages[0].extract_text() for r in results]
        for value, rendered in zip(("Assembly winterized", "CV2 leaked", "9.4",
                                    "CV1 BELOW 5 PSI MINIMUM; CV2 BELOW 1 PSI MINIMUM"), texts):
            self.assertIn(value, rendered)

    def test_invalid_rpba_combined_blocks_mixed_job_before_render(self):
        for old, new in (
            ("First Check Reading: 3.2", "First Check Reading: 5.0"),
            ("First Check Condition: LEAKED", "First Check Condition: CLOSED TIGHT"),
            ("Second Check Condition: LEAKED", "Second Check Condition: CLOSED TIGHT"),
            ("Relief Valve Reading:", "Relief Valve Reading: DNO"),
            ("Relief Valve Reading:", "Relief Valve Reading: 1.6"),
            ("Relief Valve Condition:", "Relief Valve Condition: OPENED"),
            ("REMARKS: \n", "REMARKS: UNKNOWN\n"),
            ("Repairs Made and Materials Used: NONE", "Repairs Made and Materials Used: REPAIRED"),
            ("REMARKS:", "After-Repair First Check: 8.0\nREMARKS:"),
        ):
            with self.subTest(new=new):
                _, blank, output = self.make_workspace()
                text = rpba_combined_text(mixed=True).replace(old, new, 1)
                with patch("project_fred.twu_execution.render_twu_report") as render:
                    with self.assertRaises(TwuProductionExecutionError):
                        execute_twu_production(text, blank, output)
                    render.assert_not_called()
                self.assertFalse(output.exists())

    def test_rpba_combined_release_protections(self):
        from project_fred.twu_pdf import TwuPdfError, render_twu_report

        _, blank, output = self.make_workspace()
        results = execute_twu_production(rpba_combined_text(), blank, output)
        before = results[0].output_path.read_bytes()
        with self.assertRaises(TwuProductionExecutionError):
            execute_twu_production(rpba_combined_text(), blank, output)
        self.assertEqual(results[0].output_path.read_bytes(), before)
        _, blank, output = self.make_workspace()
        def render_then_fail(*, blank_path, output_path, data):
            if data.assembly_type == "DCVA":
                raise TwuPdfError("Simulated later render failure")
            return render_twu_report(blank_path, output_path, data)
        with patch("project_fred.twu_execution.render_twu_report", side_effect=render_then_fail):
            with self.assertRaises(TwuProductionExecutionError):
                execute_twu_production(rpba_combined_text(mixed=True), blank, output)
        self.assertEqual(list(output.iterdir()), [])


    def test_numeric_rv_cv2_end_to_end_with_supplied_or_fallback_remark(self):
        for remark in ("", "RV opened below minimum and CV2 leaked"):
            with self.subTest(remark=remark):
                _, blank, output = self.make_workspace()
                results = execute_twu_production(numeric_rv_cv2_fail_text(remark=remark), blank, output)
                self.assertEqual(len(results), 1)
                self.assertEqual(results[0].filename, 'Example Site 20 DOM 82926.pdf')
                reader = PdfReader(results[0].output_path)
                self.assertEqual(len(reader.pages), 1)
                self.assertNotIn("/Annots", reader.pages[0])
                self.assertNotIn("/AcroForm", reader.trailer["/Root"])
                text = reader.pages[0].extract_text()
                for value in ("8.0", "0.6", "1.6", "None", remark or
                              "CV2 BELOW 1 PSI MINIMUM; RELIEF VALVE BELOW 2 PSI MINIMUM"):
                    self.assertIn(value, text)
                if remark:
                    self.assertNotIn("CV2 BELOW 1 PSI MINIMUM; RELIEF VALVE BELOW 2 PSI MINIMUM", text)

    def test_numeric_rv_cv2_mixed_pass_fail_uatt_release(self):
        _, blank, output = self.make_workspace()
        text, tester = uatt_text(mixed=True).split("TESTER INFORMATION", 1)
        combined = numeric_rv_cv2_fail_text().split("ASSEMBLY 1", 1)[1].split("TESTER INFORMATION", 1)[0]
        text += "ASSEMBLY 4" + combined + "TESTER INFORMATION" + tester
        results = execute_twu_production(text, blank, output)
        self.assertEqual(len(results), 4)
        texts = [PdfReader(r.output_path).pages[0].extract_text() for r in results]
        for value, rendered in zip(("Assembly winterized", "CV2 leaked", "9.4",
                                    "CV2 BELOW 1 PSI MINIMUM; RELIEF VALVE BELOW 2 PSI MINIMUM"), texts):
            self.assertIn(value, rendered)

    def test_invalid_numeric_rv_cv2_blocks_mixed_job_before_render(self):
        for old, new in (
            ("First Check Reading: 8.0", "First Check Reading: 4.9"),
            ("First Check Condition: CLOSED TIGHT", "First Check Condition: LEAKED"),
            ("Second Check Condition: LEAKED", "Second Check Condition: CLOSED TIGHT"),
            ("Relief Valve Reading: 1.6", "Relief Valve Reading: DNO"),
            ("Relief Valve Condition: OPENED", "Relief Valve Condition: DID NOT OPEN"),
            ("REMARKS: \n", "REMARKS: UNKNOWN\n"),
            ("Repairs Made and Materials Used: NONE", "Repairs Made and Materials Used: REPAIRED"),
            ("REMARKS:", "After-Repair First Check: 8.0\nREMARKS:"),
        ):
            with self.subTest(new=new):
                _, blank, output = self.make_workspace()
                text = numeric_rv_cv2_fail_text(mixed=True).replace(old, new, 1)
                with patch("project_fred.twu_execution.render_twu_report") as render:
                    with self.assertRaises(TwuProductionExecutionError):
                        execute_twu_production(text, blank, output)
                    render.assert_not_called()
                self.assertFalse(output.exists())

    def test_numeric_rv_cv2_release_protections(self):
        from project_fred.twu_pdf import TwuPdfError, render_twu_report

        _, blank, output = self.make_workspace()
        results = execute_twu_production(numeric_rv_cv2_fail_text(), blank, output)
        before = results[0].output_path.read_bytes()
        with self.assertRaises(TwuProductionExecutionError):
            execute_twu_production(numeric_rv_cv2_fail_text(), blank, output)
        self.assertEqual(results[0].output_path.read_bytes(), before)
        _, blank, output = self.make_workspace()
        def render_then_fail(*, blank_path, output_path, data):
            if data.assembly_type == "DCVA":
                raise TwuPdfError("Simulated later render failure")
            return render_twu_report(blank_path, output_path, data)
        with patch("project_fred.twu_execution.render_twu_report", side_effect=render_then_fail):
            with self.assertRaises(TwuProductionExecutionError):
                execute_twu_production(numeric_rv_cv2_fail_text(mixed=True), blank, output)
        self.assertEqual(list(output.iterdir()), [])


    def test_dcva_combined_end_to_end_with_supplied_or_fallback_remark(self):
        for remark in ("", "Both checks leaked below minimum"):
            with self.subTest(remark=remark):
                _, blank, output = self.make_workspace()
                results = execute_twu_production(dcva_combined_text(remark=remark), blank, output)
                self.assertEqual(len(results), 1)
                self.assertEqual(results[0].filename, 'Example Site 20 FIRE 82926.pdf')
                reader = PdfReader(results[0].output_path)
                self.assertEqual(len(reader.pages), 1)
                self.assertNotIn("/Annots", reader.pages[0])
                self.assertNotIn("/AcroForm", reader.trailer["/Root"])
                text = reader.pages[0].extract_text()
                for value in ("0.6", "None", remark or "CV1 AND CV2 BELOW 1 PSI MINIMUM"):
                    self.assertIn(value, text)
                if remark:
                    self.assertNotIn("CV1 AND CV2 BELOW 1 PSI MINIMUM", text)

    def test_dcva_combined_mixed_pass_fail_uatt_release(self):
        _, blank, output = self.make_workspace()
        text, tester = uatt_text(mixed=True).split("TESTER INFORMATION", 1)
        combined = dcva_combined_text().split("ASSEMBLY 1", 1)[1].split("TESTER INFORMATION", 1)[0]
        text += "ASSEMBLY 4" + combined + "TESTER INFORMATION" + tester
        results = execute_twu_production(text, blank, output)
        self.assertEqual(len(results), 4)
        texts = [PdfReader(r.output_path).pages[0].extract_text() for r in results]
        for value, rendered in zip(("Assembly winterized", "CV2 leaked", "9.4",
                                    "CV1 AND CV2 BELOW 1 PSI MINIMUM"), texts):
            self.assertIn(value, rendered)

    def test_invalid_dcva_combined_blocks_mixed_job_before_render(self):
        for old, new in (
            ("First Check Condition: LEAKED", "First Check Condition: CLOSED TIGHT"),
            ("Second Check Condition: LEAKED", "Second Check Condition: CLOSED TIGHT"),
            ("Relief Valve Reading:", "Relief Valve Reading: 0"),
            ("REMARKS: \n", "REMARKS: UNKNOWN\n"),
            ("Repairs Made and Materials Used: NONE", "Repairs Made and Materials Used: REPAIRED"),
            ("REMARKS:", "After-Repair First Check: 2.0\nREMARKS:"),
        ):
            with self.subTest(new=new):
                _, blank, output = self.make_workspace()
                text = dcva_combined_text(mixed=True).replace(old, new, 1)
                with patch("project_fred.twu_execution.render_twu_report") as render:
                    with self.assertRaises(TwuProductionExecutionError):
                        execute_twu_production(text, blank, output)
                    render.assert_not_called()
                self.assertFalse(output.exists())

    def test_dcva_combined_release_protections(self):
        from project_fred.twu_pdf import TwuPdfError, render_twu_report

        _, blank, output = self.make_workspace()
        results = execute_twu_production(dcva_combined_text(), blank, output)
        before = results[0].output_path.read_bytes()
        with self.assertRaises(TwuProductionExecutionError):
            execute_twu_production(dcva_combined_text(), blank, output)
        self.assertEqual(results[0].output_path.read_bytes(), before)
        _, blank, output = self.make_workspace()
        def render_then_fail(*, blank_path, output_path, data):
            if data.assembly_type == "RPBA":
                raise TwuPdfError("Simulated later render failure")
            return render_twu_report(blank_path, output_path, data)
        with patch("project_fred.twu_execution.render_twu_report", side_effect=render_then_fail):
            with self.assertRaises(TwuProductionExecutionError):
                execute_twu_production(dcva_combined_text(mixed=True), blank, output)
        self.assertEqual(list(output.iterdir()), [])


    def test_uatt_both_assemblies_and_aliases_end_to_end(self):
        for kind in ("RPBA", "DCVA"):
            for alias in ("UATT", "UTT", "UNABLE TO TEST"):
                with self.subTest(kind=kind, alias=alias):
                    _, blank, output = self.make_workspace()
                    results = execute_twu_production(uatt_text(kind, alias, "Water shut off"), blank, output)
                    self.assertEqual(len(results), 1)
                    service = "DOM" if kind == "RPBA" else "FIRE"
                    self.assertEqual(results[0].filename, f"Example Site 20 {service} 82926.pdf")
                    reader = PdfReader(results[0].output_path)
                    self.assertEqual(len(reader.pages), 1)
                    self.assertNotIn("/Annots", reader.pages[0])
                    self.assertNotIn("/AcroForm", reader.trailer["/Root"])
                    text = reader.pages[0].extract_text()
                    for value in ("Water shut off", "None", 'Example Site 20', '112 Example St',
                                  'Test Tech 01', 'G00001', "08/29/2026"):
                        self.assertIn(value, text)

    def test_mixed_pass_fail_uatt_job_and_distinct_preflight(self):
        _, blank, output = self.make_workspace()
        results = execute_twu_production(uatt_text(mixed=True), blank, output)
        self.assertEqual(len(results), 3)
        self.assertEqual([r.filename for r in results], [
            'Example Site 20 DOM 1 82926.pdf', 'Example Site 20 FIRE 82926.pdf',
            'Example Site 20 DOM 2 82926.pdf',
        ])
        texts = [PdfReader(r.output_path).pages[0].extract_text() for r in results]
        self.assertIn("Assembly winterized", texts[0])
        self.assertIn("CV2 leaked", texts[1])
        self.assertIn("9.4", texts[2])

    def test_invalid_uatt_blocks_whole_job_before_rendering(self):
        for old, new in (
            ("REMARKS: Assembly winterized", "REMARKS:"),
            ("REMARKS: Assembly winterized", "REMARKS: UATT"),
            ("First Check Reading:", "First Check Reading: 0"),
            ("First Check Condition:", "First Check Condition: CLOSED TIGHT"),
            ("Second Check Reading:", "Second Check Reading: 1.6"),
            ("Relief Valve Reading:", "Relief Valve Reading: DNO"),
            ("Relief Valve Condition:", "Relief Valve Condition: OPENED"),
            ("Repairs Made and Materials Used: NONE", "Repairs Made and Materials Used: REPAIRED"),
            ("REMARKS:", "After-Repair First Check: 8.0\nREMARKS:"),
            ("REMARKS:", "Air Inlet Reading: 0\nREMARKS:"),
            ("REMARKS:", "After-Repair First Check Condition: CLOSED TIGHT\nREMARKS:"),
            ("TEST RESULT: UATT", "TEST RESULT: UATT\nTEST RESULT: PASS"),
            ("TEST RESULT: UATT", "TEST RESULT: FAIL/UATT"),
            ("TEST RESULT: UATT", "TEST RESULT:"),
            ("Assembly Type: RPBA", "Assembly Type: PVB"),
        ):
            with self.subTest(new=new):
                _, blank, output = self.make_workspace()
                text = uatt_text(mixed=True).replace(old, new, 1)
                with patch("project_fred.twu_execution.render_twu_report") as render:
                    with self.assertRaises(TwuProductionExecutionError):
                        execute_twu_production(text, blank, output)
                    render.assert_not_called()
                self.assertFalse(output.exists())

    def test_uatt_no_overwrite_and_later_render_failure_release_nothing(self):
        from project_fred.twu_pdf import TwuPdfError, render_twu_report

        _, blank, output = self.make_workspace()
        results = execute_twu_production(uatt_text(), blank, output)
        before = results[0].output_path.read_bytes()
        with self.assertRaises(TwuProductionExecutionError):
            execute_twu_production(uatt_text(), blank, output)
        self.assertEqual(results[0].output_path.read_bytes(), before)
        _, blank, output = self.make_workspace()
        def render_then_fail(*, blank_path, output_path, data):
            if data.assembly_type == "DCVA":
                raise TwuPdfError("Simulated later render failure")
            return render_twu_report(blank_path, output_path, data)
        with patch("project_fred.twu_execution.render_twu_report", side_effect=render_then_fail):
            with self.assertRaises(TwuProductionExecutionError):
                execute_twu_production(uatt_text(mixed=True), blank, output)
        self.assertEqual(list(output.iterdir()), [])


    def test_numeric_rv_fail_end_to_end_and_existing_case_release(self):
        for mixed in (False, True):
            for remark in ("", "RV opened below minimum"):
                with self.subTest(mixed=mixed, remark=remark):
                    _, blank, output = self.make_workspace()
                    results = execute_twu_production(numeric_rv_fail_text(mixed, remark), blank, output)
                    self.assertEqual([result.filename for result in results],
                                     ['Example Site 20 DOM 82926.pdf'] +
                                     (['Example Site 20 FIRE 82926.pdf'] if mixed else []))
                    reader = PdfReader(results[0].output_path)
                    self.assertEqual(len(reader.pages), 1)
                    self.assertNotIn("/AcroForm", reader.trailer["/Root"])
                    self.assertNotIn("/Annots", reader.pages[0])
                    text = reader.pages[0].extract_text()
                    for value in ("8.0", "1.6", "None", remark or "RELIEF VALVE BELOW 2 PSI MINIMUM"):
                        self.assertIn(value, text)
                    if remark:
                        self.assertNotIn("RELIEF VALVE BELOW 2 PSI MINIMUM", text)
                    if mixed:
                        self.assertIn("3.8", PdfReader(results[1].output_path).pages[0].extract_text())

    def test_numeric_rv_fail_invalid_combination_blocks_whole_job(self):
        for old, new in (
            ("First Check Reading: 8.0", "First Check Reading: 4.9"),
            ("Second Check Reading: 1.6", "Second Check Reading: 0.6"),
            ("Relief Valve Reading: 1.6", "Relief Valve Reading: DNO"),
            ("REMARKS: \nTEST RESULT: FAIL", "REMARKS: UNKNOWN\nTEST RESULT: FAIL"),
            ("Relief Valve Condition: OPENED", "Relief Valve Condition: DID NOT OPEN"),
            ("Repairs Made and Materials Used: NONE", "Repairs Made and Materials Used: REPAIRED"),
            ("REMARKS:", "After-Repair First Check: 8.0\nREMARKS:"),
        ):
            with self.subTest(new=new):
                _, blank, output = self.make_workspace()
                text = numeric_rv_fail_text(mixed=True).replace(old, new, 1)
                with patch("project_fred.twu_execution.render_twu_report") as render:
                    with self.assertRaises(TwuProductionExecutionError):
                        execute_twu_production(text, blank, output)
                    render.assert_not_called()
                self.assertFalse(output.exists())

    def test_numeric_rv_fail_release_protections(self):
        from project_fred.twu_pdf import TwuPdfError, render_twu_report

        _, blank, output = self.make_workspace()
        results = execute_twu_production(numeric_rv_fail_text(), blank, output)
        before = results[0].output_path.read_bytes()
        with self.assertRaises(TwuProductionExecutionError):
            execute_twu_production(numeric_rv_fail_text(), blank, output)
        self.assertEqual(results[0].output_path.read_bytes(), before)
        _, blank, output = self.make_workspace()
        def render_then_fail(*, blank_path, output_path, data):
            if data.assembly_type == "DCVA":
                raise TwuPdfError("Simulated later render failure")
            return render_twu_report(blank_path, output_path, data)
        with patch("project_fred.twu_execution.render_twu_report", side_effect=render_then_fail):
            with self.assertRaises(TwuProductionExecutionError):
                execute_twu_production(numeric_rv_fail_text(mixed=True), blank, output)
        self.assertEqual(list(output.iterdir()), [])


    def test_dcva_cv1_end_to_end_and_mixed_job(self):
        for mixed in (False, True):
            for remark in ("", "First check leaked at 0.6 psi"):
                with self.subTest(mixed=mixed, remark=remark):
                    _, blank, output = self.make_workspace()
                    results = execute_twu_production(dcva_cv1_text(mixed, remark), blank, output)
                    self.assertEqual(len(results), 2 if mixed else 1)
                    self.assertEqual(results[-1].filename, 'Example Site 20 FIRE 82926.pdf')
                    reader = PdfReader(results[-1].output_path)
                    self.assertEqual(len(reader.pages), 1)
                    self.assertNotIn("/AcroForm", reader.trailer["/Root"])
                    self.assertNotIn("/Annots", reader.pages[0])
                    text = reader.pages[0].extract_text()
                    for value in ("0.6", "1.6", "None", remark or "CV1 BELOW 1 PSI MINIMUM"):
                        self.assertIn(value, text)
                    if remark:
                        self.assertNotIn("CV1 BELOW 1 PSI MINIMUM", text)
                    if mixed:
                        self.assertIn("9.4", PdfReader(results[0].output_path).pages[0].extract_text())

    def test_dcva_cv1_unreviewed_combination_blocks_whole_job(self):
        _, blank, output = self.make_workspace()
        text = dcva_cv1_text(mixed=True).replace(
            "Second Check Reading: 1.6\nSecond Check Condition: CLOSED TIGHT",
            "Second Check Reading: 0.6\nSecond Check Condition: LEAKED",
        ).replace("Relief Valve Reading:\nRelief Valve Condition:",
                  "Relief Valve Reading: 0\nRelief Valve Condition:")
        with patch("project_fred.twu_execution.render_twu_report") as render:
            with self.assertRaises(TwuProductionExecutionError):
                execute_twu_production(text, blank, output)
            render.assert_not_called()
        self.assertFalse(output.exists())

    def test_dcva_cv1_release_protections(self):
        _, blank, output = self.make_workspace()
        results = execute_twu_production(dcva_cv1_text(), blank, output)
        before = results[0].output_path.read_bytes()
        with self.assertRaises(TwuProductionExecutionError):
            execute_twu_production(dcva_cv1_text(), blank, output)
        self.assertEqual(results[0].output_path.read_bytes(), before)
        _, blank, output = self.make_workspace()
        from project_fred.twu_pdf import TwuPdfError, render_twu_report
        def render_then_fail(*, blank_path, output_path, data):
            if data.assembly_type == "RPBA":
                raise TwuPdfError("Simulated later render failure")
            return render_twu_report(blank_path, output_path, data)
        # Put the new approved case first, followed by the existing RPBA PASS.
        text = dcva_cv1_text(mixed=True)
        common, assemblies = text.split("ASSEMBLY 1", 1)
        rpba, rest = assemblies.split("ASSEMBLY 2", 1)
        dcva, tester = rest.split("TESTER INFORMATION", 1)
        text = common + "ASSEMBLY 1" + dcva + "ASSEMBLY 2" + rpba + "TESTER INFORMATION" + tester
        with patch("project_fred.twu_execution.render_twu_report", side_effect=render_then_fail):
            with self.assertRaises(TwuProductionExecutionError):
                execute_twu_production(text, blank, output)
        self.assertEqual(list(output.iterdir()), [])


    def test_cv1_termination_end_to_end_report_and_marks(self):
        import project_fred.twu_pdf as twu_pdf

        _, blank, output = self.make_workspace()
        with patch("project_fred.twu_pdf._draw_check", wraps=twu_pdf._draw_check) as checks, patch(
            "project_fred.twu_pdf._draw_text_box", wraps=twu_pdf._draw_text_box
        ) as fields:
            results = execute_twu_production(cv1_termination_text(), blank, output)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].filename, 'Example Site 20 DOM 82926.pdf')
        self.assertEqual(results[0].output_path, output / results[0].filename)
        self.assertEqual([call.args[1] for call in checks.call_args_list], [
            twu_pdf.C[name] for name in (
                "rpba", "reason_existing", "code_yes", "aux_no", "fail",
                "initial_first_leaked", "initial_second_closed", "gauge_potable",
            )
        ])
        self.assertFalse(any(call.args[1] == twu_pdf.R["initial_relief"]
                             for call in fields.call_args_list))
        reader = PdfReader(results[0].output_path)
        self.assertEqual(len(reader.pages), 1)
        self.assertFalse(reader.pages[0].get("/Annots"))
        self.assertNotIn("/AcroForm", reader.trailer["/Root"])
        text = reader.pages[0].extract_text()
        for value in ("3.2", "1.6", "None", "CV1 BELOW 5 PSI MINIMUM"):
            self.assertIn(value, text)
        self.assertNotIn("DNO", text)

    def test_cv1_termination_and_existing_pass_release_together(self):
        _, blank, output = self.make_workspace()
        results = execute_twu_production(cv1_termination_text(mixed=True), blank, output)
        self.assertEqual([result.filename for result in results], [
            'Example Site 20 DOM 82926.pdf', 'Example Site 20 FIRE 82926.pdf',
        ])
        self.assertIn("CV1 BELOW 5 PSI MINIMUM",
                      PdfReader(results[0].output_path).pages[0].extract_text())
        self.assertIn("3.8", PdfReader(results[1].output_path).pages[0].extract_text())

    def test_invalid_cv1_combination_blocks_mixed_job_before_release(self):
        for old, new in (
            ("Relief Valve Reading:", "Relief Valve Reading: DNO"),
            ("Relief Valve Reading:", "Relief Valve Reading: 0"),
            ("Second Check Reading: 1.6", "Second Check Reading: 0.6"),
            ("Second Check Condition: CLOSED TIGHT", "Second Check Condition: LEAKED"),
            ("CV1 BELOW 5 PSI MINIMUM", "FAILED"),
            ("Repairs Made and Materials Used: NONE", "Repairs Made and Materials Used: REPAIRED"),
            ("REMARKS: CV1", "After-Repair First Check: 8.0\nREMARKS: CV1"),
        ):
            with self.subTest(new=new):
                _, blank, output = self.make_workspace()
                text = cv1_termination_text(mixed=True).replace(old, new, 1)
                with patch("project_fred.twu_execution.render_twu_report") as render:
                    with self.assertRaises(TwuProductionExecutionError):
                        execute_twu_production(text, blank, output)
                    render.assert_not_called()
                self.assertFalse(output.exists())

    def test_cv1_termination_existing_output_is_not_overwritten(self):
        _, blank, output = self.make_workspace()
        results = execute_twu_production(cv1_termination_text(), blank, output)
        before = results[0].output_path.read_bytes()
        with self.assertRaises(TwuProductionExecutionError):
            execute_twu_production(cv1_termination_text(), blank, output)
        self.assertEqual(results[0].output_path.read_bytes(), before)

    def test_cv1_termination_is_not_released_if_later_render_fails(self):
        from project_fred.twu_pdf import TwuPdfError, render_twu_report

        _, blank, output = self.make_workspace()
        def render_then_fail(*, blank_path, output_path, data):
            if data.assembly_type == "DCVA":
                raise TwuPdfError("Simulated later rendering failure")
            return render_twu_report(blank_path, output_path, data)
        with patch("project_fred.twu_execution.render_twu_report", side_effect=render_then_fail):
            with self.assertRaises(TwuProductionExecutionError):
                execute_twu_production(cv1_termination_text(mixed=True), blank, output)
        self.assertEqual(list(output.iterdir()), [])


    def test_second_release_failure_rolls_back(self):
        import shutil
        _, blank, output = self.make_workspace()
        output.mkdir()
        existing = output / "existing.pdf"
        existing.write_bytes(b"customer original")
        copy = shutil.copyfileobj
        calls = 0

        def fail_second(src, dst, *args):
            nonlocal calls
            calls += 1
            if calls == 2:
                self.assertTrue((output / 'Example Site 20 DOM 82926.pdf').exists())
                dst.write(b"partial second")
                raise OSError("second release failed")
            return copy(src, dst, *args)

        with patch("project_fred.twu_execution.shutil.copyfileobj", side_effect=fail_second):
            with self.assertRaises(TwuProductionExecutionError):
                execute_twu_production(SAMPLE_TWU, blank, output)
        self.assertEqual(calls, 2)
        self.assertEqual(list(output.iterdir()), [existing])
        self.assertEqual(existing.read_bytes(), b"customer original")

    def test_unsafe_customer_paths_rejected_before_render(self):
        root, blank, output = self.make_workspace()
        for customer in (str(root / "escaped"), r"C:\Temp\FRED", "../escaped",
                         r"..\escaped", "folder/name", r"folder\name",
                         "C:relative", r"\\server\share", "bad:name", "bad?name"):
            with self.subTest(customer=customer):
                text = SAMPLE_TWU.replace('Example Site 20', customer)
                with patch("project_fred.twu_execution.render_twu_report") as render:
                    with self.assertRaises(TwuProductionExecutionError):
                        execute_twu_production(text, blank, output)
                    render.assert_not_called()

    def test_release_collision_after_preflight(self):
        from project_fred.twu_pdf import render_twu_report
        _, blank, output = self.make_workspace()
        collision = output / 'Example Site 20 FIRE 82926.pdf'

        def render_with_collision(**kwargs):
            render_twu_report(**kwargs)
            collision.write_bytes(b"customer collision")

        with patch("project_fred.twu_execution.render_twu_report", side_effect=render_with_collision):
            with self.assertRaises(TwuProductionExecutionError):
                execute_twu_production(SAMPLE_TWU, blank, output)
        self.assertEqual(list(output.iterdir()), [collision])
        self.assertEqual(collision.read_bytes(), b"customer collision")

    def test_rollback_failure_reports_remaining_file(self):
        import shutil
        _, blank, output = self.make_workspace()
        copy = shutil.copyfileobj
        calls = 0

        def fail_second(src, dst):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise OSError("release failed")
            copy(src, dst)

        unlink = Path.unlink

        def deny_first(path, *args, **kwargs):
            if path.parent == output and " DOM " in path.name:
                raise PermissionError("rollback denied")
            return unlink(path, *args, **kwargs)

        with patch("project_fred.twu_execution.shutil.copyfileobj", side_effect=fail_second), \
                patch.object(Path, "unlink", deny_first):
            with self.assertRaises(TwuProductionExecutionError) as caught:
                execute_twu_production(SAMPLE_TWU, blank, output)
        remaining = output / 'Example Site 20 DOM 82926.pdf'
        self.assertTrue(remaining.exists())
        self.assertIn(str(remaining), str(caught.exception))
        self.assertIn("rollback failed", str(caught.exception))
        self.assertEqual(list(output.iterdir()), [remaining])

    def test_execution_preserves_source_records_for_pass_fail_uatt(self):
        from copy import deepcopy
        from project_fred.twu_parser import parse_twu
        from project_fred.twu_adapter import adapt_twu
        for text in (SAMPLE_TWU, cv1_termination_text(), uatt_text()):
            with self.subTest(text=text):
                _, blank, output = self.make_workspace()
                source = parse_twu(text)
                reports = adapt_twu(source)
                before_source, before_reports = deepcopy(source), deepcopy(reports)
                with patch("project_fred.twu_execution.parse_twu", return_value=source), \
                        patch("project_fred.twu_execution.adapt_twu", return_value=reports):
                    results = execute_twu_production(text, blank, output)
                self.assertEqual(source, before_source)
                self.assertEqual(reports, before_reports)
                self.assertEqual(len(results), len(reports))

    def make_workspace(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)

        root = Path(temp.name)
        blank = root / "twu_blank.pdf"
        output = root / "output"

        make_blank(blank)

        return root, blank, output

    def test_generates_complete_twu_job(self):
        _, blank, output = self.make_workspace()

        results = execute_twu_production(
            source_text=SAMPLE_TWU,
            blank_path=blank,
            output_dir=output,
        )

        self.assertEqual(len(results), 2)

        filenames = [result.filename for result in results]

        self.assertEqual(
            filenames,
            [
                'Example Site 20 DOM 82926.pdf',
                'Example Site 20 FIRE 82926.pdf',
            ],
        )

        for result in results:
            self.assertTrue(result.output_path.exists())

            reader = PdfReader(result.output_path)

            self.assertEqual(len(reader.pages), 1)
            self.assertFalse(reader.pages[0].get("/Annots"))
            self.assertNotIn(
                "/AcroForm",
                reader.trailer["/Root"],
            )

    def test_report_text_reaches_pdf(self):
        _, blank, output = self.make_workspace()

        results = execute_twu_production(
            SAMPLE_TWU,
            blank,
            output,
        )

        combined = "\n".join(
            PdfReader(result.output_path)
            .pages[0]
            .extract_text()
            for result in results
        )

        self.assertIn('Example Site 20', combined)
        self.assertIn('SYN026', combined)
        self.assertIn('SYN027', combined)

    def test_same_service_category_numbers_independently(self):
        _, blank, output = self.make_workspace()

        text = SAMPLE_TWU.replace(
            "Assembly Serves: FIRE",
            "Assembly Serves: DOMESTIC",
        )

        results = execute_twu_production(
            text,
            blank,
            output,
        )

        self.assertEqual(
            [result.filename for result in results],
            [
                'Example Site 20 DOM 1 82926.pdf',
                'Example Site 20 DOM 2 82926.pdf',
            ],
        )

    def test_unknown_assembly_serves_stops(self):
        _, blank, output = self.make_workspace()

        text = SAMPLE_TWU.replace(
            "Assembly Serves: FIRE",
            "Assembly Serves: PROCESS WATER",
        )

        with self.assertRaises(TwuProductionExecutionError):
            execute_twu_production(
                text,
                blank,
                output,
            )

        self.assertFalse(output.exists())

    def test_fail_stops_before_output_release(self):
        _, blank, output = self.make_workspace()

        text = SAMPLE_TWU.replace(
            "TEST RESULT: PASS",
            "TEST RESULT: FAIL",
            1,
        ).replace(
            "First Check Condition: CLOSED TIGHT",
            "First Check Condition: LEAKED",
            1,
        )

        with self.assertRaises(TwuProductionExecutionError):
            execute_twu_production(
                text,
                blank,
                output,
            )

        self.assertFalse(output.exists())

    def test_both_approved_cv2_fail_cases_render_in_same_job(self):
        _, blank, output = self.make_workspace()
        text = SAMPLE_TWU.replace(
            "Second Check Reading: 1.8\nSecond Check Condition: CLOSED TIGHT",
            "Second Check Reading: 0.6\nSecond Check Condition: LEAKED",
        ).replace(
            "REMARKS: NORTH RISER\nTEST RESULT: PASS",
            "REMARKS: CV2 failed to hold required pressure\nTEST RESULT: FAIL",
        ).replace(
            "Second Check Reading: 3.8\nSecond Check Condition: CLOSED TIGHT",
            "Second Check Reading: 0\nSecond Check Condition: LEAKED",
        ).replace(
            "REMARKS:\nTEST RESULT: PASS",
            "REMARKS: NO PRESSURE READING CV2\nTEST RESULT: FAIL",
        )

        results = execute_twu_production(text, blank, output)
        self.assertEqual(len(results), 2)
        texts = [PdfReader(result.output_path).pages[0].extract_text()
                 for result in results]
        self.assertIn("CV2 failed to hold required pressure", texts[0])
        self.assertIn("NO PRESSURE READING CV2", texts[1])
        self.assertIn("0.6", texts[0])
        self.assertIn("0", texts[1])

    def test_pass_and_approved_fail_render_in_same_job(self):
        _, blank, output = self.make_workspace()
        text = SAMPLE_TWU.replace(
            "Second Check Reading: 3.8\nSecond Check Condition: CLOSED TIGHT",
            "Second Check Reading: 0\nSecond Check Condition: LEAKED",
        ).replace(
            "REMARKS:\nTEST RESULT: PASS",
            "REMARKS: NO PRESSURE READING CV2\nTEST RESULT: FAIL",
        )

        results = execute_twu_production(text, blank, output)
        self.assertEqual(len(results), 2)
        self.assertIn("1.8", PdfReader(results[0].output_path).pages[0].extract_text())
        self.assertIn("NO PRESSURE READING CV2",
                      PdfReader(results[1].output_path).pages[0].extract_text())

    def test_negative_cv2_source_renders_zero_in_production(self):
        _, blank, output = self.make_workspace()
        text = SAMPLE_TWU.replace(
            "Second Check Reading: 3.8\nSecond Check Condition: CLOSED TIGHT",
            "Second Check Reading: -0.5\nSecond Check Condition: LEAKED",
        ).replace(
            "REMARKS:\nTEST RESULT: PASS",
            "REMARKS: CV2 leaked\nTEST RESULT: FAIL",
        )

        results = execute_twu_production(text, blank, output)
        rendered = PdfReader(results[1].output_path).pages[0].extract_text()
        self.assertIn("CV2 leaked", rendered)
        self.assertNotIn("-0.5", rendered)
        self.assertIn("0", rendered)

    def test_both_dno_cv2_patterns_produce_reports(self):
        for second, condition, remark in (
            ("1.8", "CLOSED TIGHT", "Relief Valve did not open"),
            ("0.6", "LEAKED", "Relief Valve did not open; CV2 below 1 psi"),
        ):
            with self.subTest(second=second):
                _, blank, output = self.make_workspace()
                text = SAMPLE_TWU.replace(
                    "Relief Valve Reading: 2.4\nRelief Valve Condition: OPENED",
                    "Relief Valve Reading: DNO\nRelief Valve Condition:",
                ).replace(
                    "Second Check Reading: 1.8\nSecond Check Condition: CLOSED TIGHT",
                    f"Second Check Reading: {second}\nSecond Check Condition: {condition}",
                ).replace(
                    "REMARKS: NORTH RISER\nTEST RESULT: PASS",
                    f"REMARKS: {remark}\nTEST RESULT: FAIL",
                )
                results = execute_twu_production(text, blank, output)
                self.assertEqual(len(results), 2)
                rendered = PdfReader(results[0].output_path).pages[0].extract_text()
                self.assertIn("9.4", rendered)
                self.assertIn(second, rendered)
                self.assertIn(remark, rendered)
                self.assertIn("None", rendered)
                self.assertNotIn("DNO", rendered)

    def test_unsupported_case_blocks_whole_job_with_dno(self):
        _, blank, output = self.make_workspace()
        text = SAMPLE_TWU.replace(
            "Relief Valve Reading: 2.4\nRelief Valve Condition: OPENED",
            "Relief Valve Reading: DNO\nRelief Valve Condition:",
        ).replace(
            "REMARKS: NORTH RISER\nTEST RESULT: PASS",
            "REMARKS: Relief Valve did not open\nTEST RESULT: FAIL",
        ).replace(
            "First Check Reading: 2.8",
            "First Check Reading: 0.5",
        )
        with self.assertRaises(TwuProductionExecutionError):
            execute_twu_production(text, blank, output)
        self.assertFalse(output.exists())

    def test_invalid_pass_reading_stops_whole_job(self):
        _, blank, output = self.make_workspace()
        text = SAMPLE_TWU.replace("Second Check Reading: 3.8",
                                  "Second Check Reading: NaN")
        with self.assertRaises(TwuProductionExecutionError):
            execute_twu_production(text, blank, output)
        self.assertFalse(output.exists())

    def test_existing_output_is_never_overwritten(self):
        _, blank, output = self.make_workspace()
        output.mkdir()

        existing = output / 'Example Site 20 DOM 82926.pdf'
        existing.write_bytes(b"DO NOT OVERWRITE")

        with self.assertRaises(TwuProductionExecutionError):
            execute_twu_production(
                SAMPLE_TWU,
                blank,
                output,
            )

        self.assertEqual(
            existing.read_bytes(),
            b"DO NOT OVERWRITE",
        )

    def test_wrong_municipality_stops(self):
        _, blank, output = self.make_workspace()

        text = SAMPLE_TWU.replace(
            "Municipality: TWU",
            "Municipality: CAW",
        )

        with self.assertRaises(TwuProductionExecutionError):
            execute_twu_production(
                text,
                blank,
                output,
            )

        self.assertFalse(output.exists())

    def test_render_failure_releases_nothing(self):
        _, blank, output = self.make_workspace()

        call_count = 0

        def fake_render(*, blank_path, output_path, data):
            nonlocal call_count
            call_count += 1

            if call_count == 2:
                from project_fred.twu_pdf import TwuPdfError
                raise TwuPdfError("synthetic render failure")

            Path(output_path).write_bytes(b"staged")

        with patch(
            "project_fred.twu_execution.render_twu_report",
            side_effect=fake_render,
        ):
            with self.assertRaises(TwuProductionExecutionError):
                execute_twu_production(
                    SAMPLE_TWU,
                    blank,
                    output,
                )

        self.assertTrue(output.exists())
        self.assertEqual(
            list(output.iterdir()),
            [],
        )


if __name__ == "__main__":
    unittest.main()
