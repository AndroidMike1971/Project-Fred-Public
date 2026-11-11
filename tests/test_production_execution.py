# All populated identities and identifiers in these fixtures are synthetic.
import tempfile
import unittest
from pathlib import Path

from pypdf import PdfReader
from reportlab.pdfgen import canvas

from project_fred.generic_adapter import (
    GenericReportOptions,
    TechnicianGaugeConfig,
)
from project_fred.parser import parse_upt
from project_fred.production_execution import (
    ProductionExecutionError,
    execute_generic_production,
)


CONFIG = TechnicianGaugeConfig(
    tester_name='Test Tech 03',
    att_number='T01',
    rt_number='T02',
    telephone='202-555-0101',

    gauge_make="Wilkins",
    gauge_model="TK-9A",
    gauge_serial='G00001',
    gauge_calibration_date="02/17/2026",
)


GENERIC_TEMPLATE = """
==================================================
LOCATION 1
==================================================

Customer: Example Site 01
Address: 101 Example St
Example City 01, AR 00000
Type: COMMERCIAL
Form: (C / CC / G) G
Date: 08/26/2026
Time: 0800am

#1
F/D/I: F
R/D: D
Make: WILKINS
Model: 350ADA
Size: 6"
SN: SYN001
Loc: RISER ROOM
Ht: 18"
FP: IB

CV1: 3.4
RV:
CV2: 1.2
Remarks: CONF# 1234567

--------------------------------------------------

#2
F/D/I: D
R/D: R
Make: WATTS
Model: 957
Size: 2"
SN: SYN020
Loc: MECHANICAL ROOM
Ht: 24"
FP: HB

CV1: 8.2
RV: 3.1
CV2: 2.0
Remarks:
"""


def make_blank(path):
    c = canvas.Canvas(
        str(path),
        pagesize=(612, 792),
    )
    c.showPage()
    c.save()


class ProductionExecutionTests(unittest.TestCase):

    def make_workspace(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)

        root = Path(temp.name)
        blank = root / "blank.pdf"
        output = root / "output"

        make_blank(blank)

        return root, blank, output


    def test_upt_to_two_generic_pdfs(self):
        _, blank, output = self.make_workspace()

        locations = parse_upt(GENERIC_TEMPLATE)

        results = execute_generic_production(
            locations=locations,
            blank_path=blank,
            output_dir=output,
            config=CONFIG,
        )

        self.assertEqual(len(results), 2)

        for result in results:
            self.assertTrue(result.output_path.exists())

            reader = PdfReader(result.output_path)

            self.assertEqual(len(reader.pages), 1)
            self.assertFalse(
                reader.pages[0].get("/Annots")
            )
            self.assertNotIn(
                "/AcroForm",
                reader.trailer["/Root"],
            )


    def test_generated_reports_contain_source_data(self):
        _, blank, output = self.make_workspace()

        locations = parse_upt(GENERIC_TEMPLATE)

        results = execute_generic_production(
            locations=locations,
            blank_path=blank,
            output_dir=output,
            config=CONFIG,
        )

        combined_text = "\n".join(
            PdfReader(result.output_path)
            .pages[0]
            .extract_text()
            for result in results
        )

        self.assertIn('Example Site 01', combined_text)
        self.assertIn("WILKINS", combined_text)
        self.assertIn("350ADA", combined_text)
        self.assertIn('SYN001', combined_text)
        self.assertIn("CONF# 1234567", combined_text)

        self.assertIn("WATTS", combined_text)
        self.assertIn("957", combined_text)
        self.assertIn('SYN020', combined_text)
        self.assertIn("3.1", combined_text)


    def test_per_assembly_options_reach_renderer(self):
        _, blank, output = self.make_workspace()

        locations = parse_upt(GENERIC_TEMPLATE)

        results = execute_generic_production(
            locations=locations,
            blank_path=blank,
            output_dir=output,
            config=CONFIG,
            options={
                (1, 1): GenericReportOptions(
                    installation_type="Isolation",
                    supply_pressure="72 psi",
                )
            },
        )

        first_text = (
            PdfReader(results[0].output_path)
            .pages[0]
            .extract_text()
        )

        self.assertIn("72 psi", first_text)


    def test_non_generic_route_stops_before_output(self):
        _, blank, output = self.make_workspace()

        template = GENERIC_TEMPLATE.replace(
            "Form: (C / CC / G) G",
            "Form: (C / CC / G) C",
        )

        locations = parse_upt(template)

        with self.assertRaises(
            ProductionExecutionError
        ):
            execute_generic_production(
                locations=locations,
                blank_path=blank,
                output_dir=output,
                config=CONFIG,
            )

        self.assertFalse(output.exists())


    def test_existing_output_is_not_overwritten(self):
        _, blank, output = self.make_workspace()

        locations = parse_upt(GENERIC_TEMPLATE)

        first_run = execute_generic_production(
            locations=locations,
            blank_path=blank,
            output_dir=output,
            config=CONFIG,
        )

        original_bytes = {
            result.output_path:
            result.output_path.read_bytes()
            for result in first_run
        }

        with self.assertRaises(
            ProductionExecutionError
        ):
            execute_generic_production(
                locations=locations,
                blank_path=blank,
                output_dir=output,
                config=CONFIG,
            )

        for path, original in original_bytes.items():
            self.assertEqual(
                path.read_bytes(),
                original,
            )


if __name__ == "__main__":
    unittest.main()
