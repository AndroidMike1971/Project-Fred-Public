# All populated identities and identifiers in these fixtures are synthetic.
import tempfile
import unittest
from pathlib import Path

from pypdf import PdfReader
from reportlab.pdfgen import canvas

from project_fred.caw_pdf import (
    CawPdfError,
    CawReportData,
    render_caw_report,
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
        date_of_test="07/17/2026",
        test_time="1330",

        customer_name='Example Site 03',
        service_address='104 Example St, Example City 04, AR 00000',
        business_type="ARENA",

        service_type="F",
        assembly_type="D",

        size='8"',
        manufacturer="AMES",
        model="3000SE",
        serial_number='SYN004',
        assembly_location="PUMP ROOM",
        height='24"',
        freeze_protection="IB",

        cv1="2.0",
        cv2="2.8",

        tester_name='Test Tech 01',
        att_number='T01',
        company_name='Example Co 01',
        tester_phone='202-555-0101',

        gauge_serial='G00001',
        gauge_calibration_date="02/17/2026",

        confirmation_number='CF0003',
    )

    values.update(changes)

    return CawReportData(**values)


def rpza_data(**changes):
    values = dict(
        date_of_test="06/30/2026",
        test_time="1430",

        customer_name='Example Site 04',
        service_address='105 Example St',
        business_type="Commercial",

        service_type="D",
        assembly_type="R",

        size='1 1/2"',
        manufacturer="WILKINS",
        model="975XL",
        serial_number='SYN005',
        assembly_location="CHENAL COLLISION CENTER",
        height='18"',
        freeze_protection="IB",

        cv1="10.0",
        rv="4.0",
        cv2="2.8",

        tester_name='Test Tech 01',
        att_number='T01',
        company_name='Example Co 01',
        tester_phone='202-555-0101',

        gauge_serial='G00001',
        gauge_calibration_date="02/17/2026",
    )

    values.update(changes)

    return CawReportData(**values)


class CawPdfTests(unittest.TestCase):

    def render(self, data):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)

        root = Path(temp.name)

        blank = root / "blank.pdf"
        output = root / "report.pdf"

        make_blank(blank)

        render_caw_report(
            blank_path=blank,
            output_path=output,
            data=data,
        )

        return output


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
            'Example Site 03',
            text,
        )
        self.assertIn("3000SE", text)
        self.assertIn('SYN004', text)
        self.assertIn("2.0", text)
        self.assertIn("2.8", text)


    def test_rpza_renders_buffer(self):
        output = self.render(
            rpza_data()
        )

        text = (
            PdfReader(output)
            .pages[0]
            .extract_text()
        )

        self.assertIn("10.0", text)
        self.assertIn("4.0", text)
        self.assertIn("6.0", text)
        self.assertIn("2.8", text)


    def test_service_line_defaults_to_assembly_size(self):
        output = self.render(
            rpza_data()
        )

        text = (
            PdfReader(output)
            .pages[0]
            .extract_text()
        )

        self.assertGreaterEqual(
            text.count('1 1/2"'),
            2,
        )


    def test_optional_account_meter_and_pressures(self):
        output = self.render(
            dcva_data(
                account_number='AC0002',
                meter_number='MT0002',
                supply_pressure="72",
                discharge_pressure="66",
            )
        )

        text = (
            PdfReader(output)
            .pages[0]
            .extract_text()
        )

        self.assertIn('AC0002', text)
        self.assertIn('MT0002', text)
        self.assertIn("72", text)
        self.assertIn("66", text)


    def test_confirmation_number_uses_dedicated_line(self):
        output = self.render(
            dcva_data(
                confirmation_number='CF0003'
            )
        )

        text = (
            PdfReader(output)
            .pages[0]
            .extract_text()
        )

        self.assertIn(
            'CONF #CF0003',
            text,
        )


    def test_new_install_information_is_supported(self):
        output = self.render(
            dcva_data(
                installation_status="new",
                date_installed="08/26/2026",
                installation_company='Example Co 02',
                installation_company_phone='202-555-0102',
            )
        )

        text = (
            PdfReader(output)
            .pages[0]
            .extract_text()
        )

        self.assertIn(
            "08/26/2026",
            text,
        )
        self.assertIn(
            'Example Co 02',
            text,
        )
        self.assertIn(
            '202-555-0102',
            text,
        )


    def test_hb_and_oe_freeze_protection_are_supported(self):
        for freeze in ("HB", "OE"):
            with self.subTest(freeze=freeze):
                output = self.render(
                    dcva_data(
                        freeze_protection=freeze
                    )
                )

                self.assertTrue(
                    output.exists()
                )


    def test_fail_rendering_stops_until_mapped(self):
        with self.assertRaises(
            CawPdfError
        ):
            self.render(
                dcva_data(
                    passed=False
                )
            )


if __name__ == "__main__":
    unittest.main()
