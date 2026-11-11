# All populated identities and identifiers in these fixtures are synthetic.
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from pypdf import PdfReader
from reportlab.pdfgen import canvas

import project_fred.generic_pdf as generic_pdf
from project_fred.generic_adapter import (
    GenericReportOptions,
    TechnicianGaugeConfig,
    build_generic_report_data,
)
from project_fred.generic_pdf import (
    GenericReportData,
    render_generic_report,
)
from project_fred.parser import parse_upt
from project_fred.production_execution import (
    execute_generic_production,
    execute_production,
)
from project_fred.validation import validate_assembly


CONFIG = TechnicianGaugeConfig(
    tester_name='Test Tech 01',
    att_number='T01',
    rt_number='T02',
    telephone='202-555-0101',
    gauge_make="WILKINS",
    gauge_model="TK-9A",
    gauge_serial='G00001',
    gauge_calibration_date="02/17/2026",
)


def make_blank(path):
    c = canvas.Canvas(str(path), pagesize=(612, 792))
    c.showPage()
    c.save()


def base_report(**changes):
    values = dict(
        date_of_test="08/29/2026",
        customer_name='Example Site 10',
        street='108 Example St',
        city='Example City 01',
        state="AR",
        postal_code='00000',
        service_type="D",
        assembly_type="D",
        size='2"',
        manufacturer="WILKINS",
        model="350ADA",
        serial_number='SYN008',
        assembly_location="RISER ROOM",
        cv1="0.6",
        cv2="1.8",
        rv=None,
        gauge_make="WILKINS",
        gauge_model="TK-9A",
        gauge_serial='G00001',
        gauge_calibration_date="02/17/2026",
        tester_name='Test Tech 01',
        att_number='T01',
        rt_number='T02',
        telephone='202-555-0101',
        signature_date="08/29/2026",
        tester_signature='Test Tech 01',
        installation_type="Containment",
        remarks="CV1 FAILED - LEAKED",
        passed=False,
    )
    values.update(changes)
    return GenericReportData(**values)


class GenericFailSupportTests(unittest.TestCase):

    def test_zero_floor_renders_effective_readings_and_buffer(self):
        cases = (
            (base_report(cv1="-0.0"), (349, 475), None),
            (base_report(cv1="1.2", cv2="-0.5",
                         remarks="CV2 failed."), (349, 416), None),
            (base_report(assembly_type="R", cv1="8.0", rv="-0.5",
                         cv2="1.4", remarks="RV below minimum."),
             (51, 295), "8.0"),
        )
        for data, reading_position, expected_buffer in cases:
            with self.subTest(reading_position=reading_position):
                blank, output_dir = self.make_workspace()
                output = output_dir / "report.pdf"
                with patch("project_fred.generic_pdf._draw_text",
                           wraps=generic_pdf._draw_text) as drawn:
                    render_generic_report(blank, output, data)
                readings = [call.args[3] for call in drawn.call_args_list
                            if call.args[1:3] == reading_position]
                self.assertEqual(readings, ["0"])
                text = PdfReader(output).pages[0].extract_text()
                self.assertNotIn("-0.0", text)
                self.assertNotIn("-0.5", text)
                if expected_buffer is not None:
                    buffers = [call.args[3] for call in drawn.call_args_list
                               if call.args[1:3] == (51, 276)]
                    self.assertEqual(buffers, [expected_buffer])


    def make_workspace(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        blank = root / "blank.pdf"
        output = root / "output"
        make_blank(blank)
        return blank, output

    def checked_rectangles(self, data):
        blank, output_dir = self.make_workspace()
        output = output_dir / "proof.pdf"
        original = generic_pdf._draw_check

        with patch(
            "project_fred.generic_pdf._draw_check",
            wraps=original,
        ) as mocked:
            render_generic_report(
                blank_path=blank,
                output_path=output,
                data=data,
            )

        return [call.args[1] for call in mocked.call_args_list]

    def test_dcva_fail_maps_leaked_and_closed_tight(self):
        rects = self.checked_rectangles(base_report())

        self.assertIn(generic_pdf.CHECKS["DCVA_CV1_Leaked"], rects)
        self.assertIn(generic_pdf.CHECKS["DCVA_CV2_Closed"], rects)
        self.assertIn(generic_pdf.CHECKS["Failed"], rects)
        self.assertNotIn(generic_pdf.CHECKS["Passed"], rects)

    def test_rpza_low_rv_records_actual_opening_pressure(self):
        data = base_report(
            assembly_type="R",
            cv1="8.0",
            rv="1.5",
            cv2="1.4",
            remarks="RELIEF VALVE OPENED BELOW 2.0 PSID",
        )

        blank, output_dir = self.make_workspace()
        output = output_dir / "rpza_low.pdf"
        original = generic_pdf._draw_check

        with patch(
            "project_fred.generic_pdf._draw_check",
            wraps=original,
        ) as mocked:
            render_generic_report(
                blank_path=blank,
                output_path=output,
                data=data,
            )

        rects = [call.args[1] for call in mocked.call_args_list]

        self.assertNotIn(
            generic_pdf.CHECKS["RPZA_RV_DidNotOpen"],
            rects,
        )

        text = PdfReader(output).pages[0].extract_text()
        self.assertIn("1.5", text)
        self.assertIn("6.5", text)

    def test_rpza_dno_checks_did_not_open_and_leaves_rv_text_blank(self):
        data = base_report(
            assembly_type="R",
            cv1="8.0",
            rv="DNO",
            cv2="1.4",
            remarks="RELIEF VALVE DID NOT OPEN",
        )

        blank, output_dir = self.make_workspace()
        output = output_dir / "rpza_dno.pdf"
        original = generic_pdf._draw_check

        with patch(
            "project_fred.generic_pdf._draw_check",
            wraps=original,
        ) as mocked:
            render_generic_report(
                blank_path=blank,
                output_path=output,
                data=data,
            )

        rects = [call.args[1] for call in mocked.call_args_list]

        self.assertIn(
            generic_pdf.CHECKS["RPZA_RV_DidNotOpen"],
            rects,
        )

        text = PdfReader(output).pages[0].extract_text()
        self.assertNotIn("DNO", text)

    def test_validation_accepts_dno_as_valid_fail_with_reason(self):
        locations = parse_upt(
            """
==================================================
LOCATION 1
==================================================
Customer: TEST
Address: 109 Example St
Example City 01, AR 00000
Type: COMMERCIAL
Form: (C / CC / G) G
Date: 08/29/2026
Time: 0800am

#1
F/D/I: D
R/D: R
Make: WATTS
Model: 957
Size: 2"
SN: SYN009
Loc: RISER ROOM
Ht: 24"
FP: IB

CV1: 8.0
RV: DNO
CV2: 1.4
Remarks: RELIEF VALVE DID NOT OPEN
"""
        )

        validation = validate_assembly(locations[0].assemblies[0])

        self.assertTrue(validation.ready)
        self.assertEqual(validation.result, "FAIL")
        self.assertIsNone(validation.buffer)

    def test_adapter_preserves_fail_result(self):
        locations = parse_upt(
            """
==================================================
LOCATION 1
==================================================
Customer: TEST
Address: 109 Example St
Example City 01, AR 00000
Type: COMMERCIAL
Form: (C / CC / G) G
Date: 08/29/2026
Time: 0800am

#1
F/D/I: D
R/D: D
Make: WILKINS
Model: 350ADA
Size: 2"
SN: SYN010
Loc: RISER ROOM
Ht: 24"
FP: IB

CV1: 0.6
RV:
CV2: 1.8
Remarks: CV1 FAILED
"""
        )

        location = locations[0]
        assembly = location.assemblies[0]

        report = build_generic_report_data(
            location,
            assembly,
            CONFIG,
            GenericReportOptions(),
            result="FAIL",
        )

        self.assertFalse(report.passed)

    def test_generic_executor_releases_valid_fail_report(self):
        blank, output = self.make_workspace()

        locations = parse_upt(
            """
==================================================
LOCATION 1
==================================================
Customer: Example Site 11
Address: 109 Example St
Example City 01, AR 00000
Type: COMMERCIAL
Form: (C / CC / G) G
Date: 08/29/2026
Time: 0800am

#1
F/D/I: D
R/D: D
Make: WILKINS
Model: 350ADA
Size: 2"
SN: SYN011
Loc: RISER ROOM
Ht: 24"
FP: IB

CV1: 0.6
RV:
CV2: 1.8
Remarks: CV1 FAILED - LEAKED
"""
        )

        results = execute_generic_production(
            locations=locations,
            blank_path=blank,
            output_dir=output,
            config=CONFIG,
        )

        self.assertEqual(len(results), 1)
        self.assertTrue(results[0].output_path.exists())

    def test_mixed_dispatcher_allows_generic_fail(self):
        blank, output = self.make_workspace()

        locations = parse_upt(
            """
==================================================
LOCATION 1
==================================================
Customer: Example Site 11
Address: 109 Example St
Example City 01, AR 00000
Type: COMMERCIAL
Form: (C / CC / G) G
Date: 08/29/2026
Time: 0800am

#1
F/D/I: D
R/D: R
Make: WATTS
Model: 957
Size: 2"
SN: SYN012
Loc: RISER ROOM
Ht: 24"
FP: IB

CV1: 8.0
RV: DNO
CV2: 1.4
Remarks: RELIEF VALVE DID NOT OPEN
"""
        )

        results = execute_production(
            locations=locations,
            output_dir=output,
            generic_blank_path=blank,
            generic_config=CONFIG,
        )

        self.assertEqual(len(results), 1)
        self.assertTrue(results[0].output_path.exists())


if __name__ == "__main__":
    unittest.main()
