# All populated identities and identifiers in these fixtures are synthetic.
import tempfile
import unittest
from pathlib import Path

from pypdf import PdfReader
from reportlab.pdfgen import canvas

from project_fred.generic_pdf import (
    GenericPdfError,
    GenericReportData,
    render_generic_report,
)


def make_test_blank(path):
    c = canvas.Canvas(str(path), pagesize=(612, 792))
    c.showPage()
    c.save()


def dcva_data(**changes):
    values = dict(
        date_of_test="07/08/2026",
        customer_name='Example Site 12',
        street='110 Example St',
        city='Example City 05',
        state="AR",
        postal_code='00000',
        service_type="F",
        assembly_type="D",
        size='4"',
        manufacturer="AMES",
        model="3000SSF",
        serial_number='SYN013',
        assembly_location="RISER ROOM",
        cv1="1.2",
        cv2="1.4",
        gauge_make="Wilkins",
        gauge_model="TK-9A",
        gauge_serial='G00001',
        gauge_calibration_date="02/17/2026",
        tester_name='Test Tech 03',
        att_number='T01',
        rt_number='T02',
        telephone='202-555-0101',
        signature_date="07/08/2026",
    )

    values.update(changes)
    return GenericReportData(**values)


def rpza_data(**changes):
    values = dict(
        date_of_test="07/08/2026",
        customer_name='Example Site 12',
        street='110 Example St',
        city='Example City 05',
        state="AR",
        postal_code='00000',
        service_type="D",
        assembly_type="R",
        size='3"',
        manufacturer="WATTS",
        model="LF009",
        serial_number='SYN014',
        assembly_location="RISER ROOM",
        cv1="9.0",
        rv="2.2",
        cv2="1.6",
        gauge_make="Wilkins",
        gauge_model="TK-9A",
        gauge_serial='G00001',
        gauge_calibration_date="02/17/2026",
        tester_name='Test Tech 03',
        att_number='T01',
        rt_number='T02',
        telephone='202-555-0101',
        signature_date="07/08/2026",
    )

    values.update(changes)
    return GenericReportData(**values)


class GenericPdfTests(unittest.TestCase):

    def render(self, data):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)

        temp_path = Path(temp.name)
        blank = temp_path / "blank.pdf"
        output = temp_path / "report.pdf"

        make_test_blank(blank)

        render_generic_report(
            blank_path=blank,
            output_path=output,
            data=data,
        )

        return output


    def test_dcva_pass_renders_flat_pdf(self):
        output = self.render(dcva_data())

        reader = PdfReader(output)

        self.assertEqual(len(reader.pages), 1)
        self.assertFalse(reader.pages[0].get("/Annots"))
        self.assertNotIn("/AcroForm", reader.trailer["/Root"])

        text = reader.pages[0].extract_text()

        self.assertIn(
            'Example Site 12',
            text,
        )
        self.assertIn("AMES", text)
        self.assertIn("3000SSF", text)
        self.assertIn('SYN013', text)
        self.assertIn("4 in", text)
        self.assertIn("1.2", text)
        self.assertIn("1.4", text)


    def test_rpza_pass_renders_buffer(self):
        output = self.render(rpza_data())

        text = PdfReader(output).pages[0].extract_text()

        self.assertIn("WATTS", text)
        self.assertIn("LF009", text)
        self.assertIn("9.0", text)
        self.assertIn("2.2", text)
        self.assertIn("6.8", text)
        self.assertIn("1.6", text)


    def test_supply_pressure_is_optional(self):
        output = self.render(
            dcva_data(supply_pressure="72 psi")
        )

        text = PdfReader(output).pages[0].extract_text()

        self.assertIn("72 psi", text)


    def test_isolation_is_supported(self):
        output = self.render(
            dcva_data(
                installation_type="Isolation"
            )
        )

        self.assertTrue(output.exists())

    def test_fail_rendering_is_supported(self):
        output = self.render(
            dcva_data(passed=False)
        )

        self.assertTrue(output.exists())

    def test_rpza_requires_rv(self):
        with self.assertRaises(GenericPdfError):
            self.render(
                rpza_data(rv=None)
            )


    def test_remarks_are_rendered(self):
        output = self.render(
            dcva_data(
                remarks="CONF# 1234567"
            )
        )

        text = PdfReader(output).pages[0].extract_text()

        self.assertIn(
            "CONF# 1234567",
            text,
        )


    def test_remarks_that_do_not_fit_stop(self):
        with self.assertRaises(GenericPdfError):
            self.render(
                dcva_data(
                    remarks="X" * 200
                )
            )



if __name__ == "__main__":
    unittest.main()
