# All populated identities and identifiers in these fixtures are synthetic.
import tempfile
import unittest
from pathlib import Path

from pypdf import PdfReader
from reportlab.pdfgen import canvas

from project_fred.caw_adapter import CawTechnicianConfig
from project_fred.conway_adapter import ConwayReportOptions, ConwayTechnicianConfig
from project_fred.generic_adapter import TechnicianGaugeConfig
from project_fred.parser import parse_upt
from project_fred.production_execution import (
    ProductionExecutionError,
    execute_caw_production,
    execute_conway_production,
    execute_production,
)


GENERIC_CONFIG = TechnicianGaugeConfig(
    tester_name='Test Tech 03',
    att_number='T01',
    rt_number='T02',
    telephone='202-555-0101',
    gauge_make="Wilkins",
    gauge_model="TK-9A",
    gauge_serial='G00001',
    gauge_calibration_date="02/17/2026",
)


CAW_CONFIG = CawTechnicianConfig(
    tester_name='Test Tech 01',
    att_number='T01',
    company_name='Example Co 01',
    tester_phone='202-555-0101',
    gauge_serial='G00001',
    gauge_calibration_date="02/17/2026",
)


CONWAY_CONFIG = ConwayTechnicianConfig(
    tester_name='Test Tech 01',
    att_number='T01',
    tester_phone='202-555-0101',
    gauge_calibration_date="02/17/2026",
)


CAW_TEMPLATE = """
==================================================
LOCATION 1
==================================================

Customer: Example Site 13
Address: 111 Example St
Example City 01, AR 00000
Type: COMMERCIAL
Form: (C / CC / G) C
Date: 08/26/2026
Time: 0900am

#1
F/D/I: F
R/D: D
Make: AMES
Model: 3000SE
Size: 8"
SN: SYN015
Loc: PUMP ROOM
Ht: 24"
FP: IB

CV1: 2.0
RV:
CV2: 2.8
Remarks: CONF# 7654321
"""


GENERIC_LOCATION = """
==================================================
LOCATION 1
==================================================

Customer: Example Site 14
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
SN: SYN016
Loc: RISER ROOM
Ht: 18"
FP: IB

CV1: 3.4
RV:
CV2: 1.2
Remarks:
"""


CAW_LOCATION_2 = """
==================================================
LOCATION 2
==================================================

Customer: Example Site 13
Address: 111 Example St
Example City 01, AR 00000
Type: COMMERCIAL
Form: (C / CC / G) C
Date: 08/26/2026
Time: 0900am

#1
F/D/I: D
R/D: R
Make: WILKINS
Model: 975XL
Size: 2"
SN: SYN017
Loc: MECHANICAL ROOM
Ht: 24"
FP: IB

CV1: 9.0
RV: 3.0
CV2: 1.8
Remarks: CONF# 7654322
"""


CONWAY_TEMPLATE = """
==================================================
LOCATION 1
==================================================

Customer: Example Site 15
Address: 106 Example St
Example City 02, AR 00000
Type: COMMERCIAL
Form: (C / CC / G) CC
Date: 08/29/2026
Time: 0800am

#1
F/D/I: F
R/D: D
Make: AMES
Model: C300
Size: 4"
SN: SYN018
Loc: WAREHOUSE
Ht: 18"
FP: IB

CV1: 2.8
RV:
CV2: 3.8
Remarks:
"""


CONWAY_LOCATION_3 = """
==================================================
LOCATION 3
==================================================

Customer: Example Site 15
Address: 106 Example St
Example City 02, AR 00000
Type: COMMERCIAL
Form: (C / CC / G) CC
Date: 08/29/2026
Time: 0800am

#1
F/D/I: F
R/D: D
Make: AMES
Model: C300
Size: 4"
SN: SYN019
Loc: WAREHOUSE
Ht: 18"
FP: IB

CV1: 2.8
RV:
CV2: 3.8
Remarks:
"""


def make_blank(path):
    c = canvas.Canvas(
        str(path),
        pagesize=(612, 792),
    )
    c.showPage()
    c.save()


class MultiProductionExecutionTests(unittest.TestCase):
    def test_mixed_routes_zero_floor_without_changing_source(self):
        _, generic_blank, caw_blank, conway_blank, output = self.make_workspace()
        locations = parse_upt(GENERIC_LOCATION + CAW_LOCATION_2 + CONWAY_LOCATION_3)
        generic, caw, conway = [location.assemblies[0] for location in locations]
        generic.cv2, generic.remarks = "-0.5", "CV2 below minimum."
        caw.rv, caw.remarks = "-0.5", "CONF# 7654322 RV below minimum."
        conway.cv1, conway.remarks = "-0.0", "CV1 below minimum."

        results = execute_production(
            locations, output,
            generic_blank_path=generic_blank, generic_config=GENERIC_CONFIG,
            caw_blank_path=caw_blank, caw_config=CAW_CONFIG,
            conway_blank_path=conway_blank, conway_config=CONWAY_CONFIG,
        )
        self.assertEqual(len(results), 3)
        self.assertEqual((generic.cv2, caw.rv, conway.cv1),
                         ("-0.5", "-0.5", "-0.0"))
        for result in results:
            text = PdfReader(result.output_path).pages[0].extract_text()
            self.assertNotIn("-0.5", text)
            self.assertNotIn("-0.0", text)

    def run_conway_case(self, changes, *, mixed=False, options=None):
        _, generic_blank, caw_blank, conway_blank, output = self.make_workspace()
        template = (GENERIC_LOCATION + "\n" + CAW_LOCATION_2 + "\n" + CONWAY_LOCATION_3
                    if mixed else CONWAY_TEMPLATE)
        locations = parse_upt(template)
        assembly = locations[-1].assemblies[0]
        for name, value in changes.items():
            setattr(assembly, name, value)
        if mixed:
            run = lambda: execute_production(
                locations, output, generic_blank_path=generic_blank, generic_config=GENERIC_CONFIG,
                caw_blank_path=caw_blank, caw_config=CAW_CONFIG,
                conway_blank_path=conway_blank, conway_config=CONWAY_CONFIG,
                conway_options={(3, 1): options} if options else None)
        else:
            run = lambda: execute_conway_production(
                locations, conway_blank, output, CONWAY_CONFIG,
                options={(1, 1): options} if options else None)
        return run, output

    def test_seven_conway_failures_in_dedicated_and_mixed_production(self):
        cases = (
            ("D", "0.8", "", "1.4"), ("D", "1.4", "", "0.8"),
            ("R", "5.0", "2.2", "1.2"), ("R", "7.6", "2.5", "0.8"),
            ("R", "7.6", "1.5", "1.2"), ("R", "7.6", "DNO", "1.2"),
            ("R", "4.8", "", "1.2"),
        )
        for mixed in (False, True):
            for kind, cv1, rv, cv2 in cases:
                with self.subTest(mixed=mixed, kind=kind, cv1=cv1, rv=rv, cv2=cv2):
                    run, output = self.run_conway_case(dict(assembly_type=kind,
                        cv1=cv1, rv=rv, cv2=cv2, remarks="Supplied failure; CONF #123"), mixed=mixed)
                    results = run()
                    self.assertEqual(len(results), 3 if mixed else 1)
                    self.assertEqual(len(list(output.glob("*.pdf"))), len(results))
                    reader = PdfReader(results[-1].output_path)
                    self.assertEqual(len(reader.pages), 1)
                    self.assertFalse(reader.pages[0].get("/Annots"))
                    self.assertNotIn("/AcroForm", reader.trailer["/Root"])
                    text = reader.pages[0].extract_text()
                    self.assertIn("Supplied failure; CONF #123", text)
                    self.assertNotIn("DNO", text)
                    self.assertEqual(results[-1].filename, 'Example Site 15 FIRE 82926.pdf')

    def test_unsupported_conway_failures_release_no_reports(self):
        changes = (
            dict(cv1="0.8", cv2="0.8"), dict(cv1="0.8", rv="2.0"),
            dict(assembly_type="R", cv1="4.8", rv="2.0", cv2="1.2"),
            dict(assembly_type="R", cv1="4.8", rv="", cv2="0.8"),
            dict(assembly_type="R", cv1="4.8", rv="", cv2=""),
            dict(assembly_type="R", cv1="7.6", rv="", cv2="1.2"),
            dict(assembly_type="R", cv1="7.6", rv="DNO", cv2="0.8"),
            dict(assembly_type="R", cv1="5.0", rv="2.2", cv2="0.8"),
            dict(assembly_type="R", cv1="7.6", rv="1.5", cv2="0.8"),
            dict(cv1="NaN"), dict(cv1="0.8", remarks=""),
            dict(cv1="0.8", remarks="Confirmation No. 123"),
            dict(cv1="0.8", freeze_protection="OE"),
        )
        for mixed in (False, True):
            for change in changes:
                with self.subTest(mixed=mixed, change=change):
                    values = dict(remarks="Supplied failure.")
                    values.update(change)
                    run, output = self.run_conway_case(values, mixed=mixed)
                    with self.assertRaises(ProductionExecutionError):
                        run()
                    self.assertEqual(list(output.glob("*.pdf")), [])

    def test_conway_flood_no_stops_whole_batch(self):
        for mixed in (False, True):
            with self.subTest(mixed=mixed):
                run, output = self.run_conway_case(
                    dict(cv1="0.8", remarks="CV1 below minimum."), mixed=mixed,
                    options=ConwayReportOptions(flood_protection=False))
                with self.assertRaisesRegex(ProductionExecutionError, "explicit No"):
                    run()
                self.assertEqual(list(output.glob("*.pdf")), [])

    def test_conway_render_failure_releases_no_staged_reports(self):
        for mixed in (False, True):
            with self.subTest(mixed=mixed):
                run, output = self.run_conway_case(
                    dict(cv1="0.8", remarks="Supplied failure explanation " * 30), mixed=mixed)
                with self.assertRaisesRegex(ProductionExecutionError, "too long"):
                    run()
                self.assertEqual(list(output.glob("*.pdf")), [])


    def make_workspace(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)

        root = Path(temp.name)

        generic_blank = root / "generic_blank.pdf"
        caw_blank = root / "caw_blank.pdf"
        conway_blank = root / "conway_blank.pdf"
        output = root / "output"

        make_blank(generic_blank)
        make_blank(caw_blank)
        make_blank(conway_blank)

        return (
            root,
            generic_blank,
            caw_blank,
            conway_blank,
            output,
        )


    def test_caw_executor_generates_flat_pdf(self):
        (
            _,
            _,
            caw_blank,
            _,
            output,
        ) = self.make_workspace()

        locations = parse_upt(CAW_TEMPLATE)

        results = execute_caw_production(
            locations=locations,
            blank_path=caw_blank,
            output_dir=output,
            config=CAW_CONFIG,
        )

        self.assertEqual(len(results), 1)

        reader = PdfReader(results[0].output_path)

        self.assertEqual(len(reader.pages), 1)
        self.assertFalse(reader.pages[0].get("/Annots"))
        self.assertNotIn(
            "/AcroForm",
            reader.trailer["/Root"],
        )


    def test_caw_confirmation_reaches_pdf(self):
        (
            _,
            _,
            caw_blank,
            _,
            output,
        ) = self.make_workspace()

        locations = parse_upt(CAW_TEMPLATE)

        results = execute_caw_production(
            locations=locations,
            blank_path=caw_blank,
            output_dir=output,
            config=CAW_CONFIG,
        )

        text = (
            PdfReader(results[0].output_path)
            .pages[0]
            .extract_text()
        )

        self.assertIn(
            "CONF #7654321",
            text,
        )


    def test_conway_executor_generates_flat_pdf(self):
        (
            _,
            _,
            _,
            conway_blank,
            output,
        ) = self.make_workspace()

        locations = parse_upt(CONWAY_TEMPLATE)

        results = execute_conway_production(
            locations=locations,
            blank_path=conway_blank,
            output_dir=output,
            config=CONWAY_CONFIG,
        )

        self.assertEqual(len(results), 1)

        reader = PdfReader(results[0].output_path)

        self.assertEqual(len(reader.pages), 1)
        self.assertFalse(reader.pages[0].get("/Annots"))
        self.assertNotIn(
            "/AcroForm",
            reader.trailer["/Root"],
        )

        text = reader.pages[0].extract_text()

        self.assertIn(
            'Example Site 15',
            text,
        )
        self.assertIn('SYN018', text)


    def test_mixed_generic_and_caw_batch(self):
        (
            _,
            generic_blank,
            caw_blank,
            _,
            output,
        ) = self.make_workspace()

        template = (
            GENERIC_LOCATION
            + "\n"
            + CAW_LOCATION_2
        )

        locations = parse_upt(template)

        results = execute_production(
            locations=locations,
            output_dir=output,
            generic_blank_path=generic_blank,
            generic_config=GENERIC_CONFIG,
            caw_blank_path=caw_blank,
            caw_config=CAW_CONFIG,
        )

        self.assertEqual(len(results), 2)

        combined_text = "\n".join(
            PdfReader(result.output_path)
            .pages[0]
            .extract_text()
            for result in results
        )

        self.assertIn(
            'Example Site 14',
            combined_text,
        )

        self.assertIn(
            'Example Site 13',
            combined_text,
        )

        self.assertIn('SYN016', combined_text)
        self.assertIn('SYN017', combined_text)


    def test_mixed_generic_caw_and_conway_batch(self):
        (
            _,
            generic_blank,
            caw_blank,
            conway_blank,
            output,
        ) = self.make_workspace()

        template = (
            GENERIC_LOCATION
            + "\n"
            + CAW_LOCATION_2
            + "\n"
            + CONWAY_LOCATION_3
        )

        locations = parse_upt(template)

        results = execute_production(
            locations=locations,
            output_dir=output,
            generic_blank_path=generic_blank,
            generic_config=GENERIC_CONFIG,
            caw_blank_path=caw_blank,
            caw_config=CAW_CONFIG,
            conway_blank_path=conway_blank,
            conway_config=CONWAY_CONFIG,
        )

        self.assertEqual(len(results), 3)

        combined_text = "\n".join(
            PdfReader(result.output_path)
            .pages[0]
            .extract_text()
            for result in results
        )

        self.assertIn(
            'Example Site 14',
            combined_text,
        )
        self.assertIn(
            'Example Site 13',
            combined_text,
        )
        self.assertIn(
            'Example Site 15',
            combined_text,
        )

        self.assertIn('SYN016', combined_text)
        self.assertIn('SYN017', combined_text)
        self.assertIn('SYN019', combined_text)


    def test_missing_caw_configuration_stops_batch(self):
        (
            _,
            generic_blank,
            caw_blank,
            _,
            output,
        ) = self.make_workspace()

        locations = parse_upt(CAW_TEMPLATE)

        with self.assertRaises(
            ProductionExecutionError
        ):
            execute_production(
                locations=locations,
                output_dir=output,
                generic_blank_path=generic_blank,
                generic_config=GENERIC_CONFIG,
                caw_blank_path=caw_blank,
                caw_config=None,
            )

        self.assertFalse(output.exists())


    def test_missing_conway_configuration_stops_batch(self):
        (
            _,
            generic_blank,
            caw_blank,
            conway_blank,
            output,
        ) = self.make_workspace()

        locations = parse_upt(CONWAY_TEMPLATE)

        with self.assertRaises(
            ProductionExecutionError
        ):
            execute_production(
                locations=locations,
                output_dir=output,
                generic_blank_path=generic_blank,
                generic_config=GENERIC_CONFIG,
                caw_blank_path=caw_blank,
                caw_config=CAW_CONFIG,
                conway_blank_path=conway_blank,
                conway_config=None,
            )

        self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
