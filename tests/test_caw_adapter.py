# All populated identities and identifiers in these fixtures are synthetic.
import unittest

from project_fred.caw_adapter import (
    CawAdapterError,
    CawReportOptions,
    CawTechnicianConfig,
    build_caw_report_data,
)
from project_fred.models import Assembly, Location


CONFIG = CawTechnicianConfig(
    tester_name='Test Tech 01',
    att_number='T01',
    company_name='Example Co 01',
    tester_phone='202-555-0101',
    gauge_serial='G00001',
    gauge_calibration_date="02/17/2026",
)


def caw_location(**changes):
    values = dict(
        customer='Example Site 01',
        address='101 Example St\nExample City 01, AR 00000',
        business_type="COMMERCIAL",
        form="C",
        date="08/26/2026",
        time="0800am",
    )

    values.update(changes)
    return Location(**values)


def dcva_assembly(**changes):
    values = dict(
        service_type="F",
        assembly_type="D",
        make="WILKINS",
        model="350ADA",
        size='6"',
        serial_number='SYN001',
        location="RISER ROOM",
        height='18"',
        freeze_protection="IB",

        cv1="3.4",
        rv="",
        cv2="1.2",

        remarks="CONF# 1234567",
    )

    values.update(changes)
    return Assembly(**values)


class CawAdapterTests(unittest.TestCase):

    def test_builds_caw_report_data(self):
        result = build_caw_report_data(
            caw_location(),
            dcva_assembly(),
            CONFIG,
        )

        self.assertEqual(
            result.customer_name,
            'Example Site 01',
        )

        self.assertEqual(
            result.service_address,
            '101 Example St, Example City 01, AR 00000',
        )

        self.assertEqual(
            result.business_type,
            "COMMERCIAL",
        )

        self.assertEqual(result.manufacturer, "WILKINS")
        self.assertEqual(result.model, "350ADA")
        self.assertEqual(result.serial_number, 'SYN001')
        self.assertEqual(result.height, '18"')

        self.assertEqual(
            result.gauge_serial,
            'G00001',
        )

        self.assertEqual(
            result.gauge_calibration_date,
            "02/17/2026",
        )


    def test_confirmation_is_extracted_from_remarks(self):
        result = build_caw_report_data(
            caw_location(),
            dcva_assembly(
                remarks="CONF# 1234567"
            ),
            CONFIG,
        )

        self.assertEqual(
            result.confirmation_number,
            "1234567",
        )

        self.assertEqual(
            result.remarks,
            "",
        )


    def test_other_remarks_are_preserved(self):
        result = build_caw_report_data(
            caw_location(),
            dcva_assembly(
                remarks=(
                    "CONF# 1234567 "
                    "NORTH RISER"
                )
            ),
            CONFIG,
        )

        self.assertEqual(
            result.confirmation_number,
            "1234567",
        )

        self.assertEqual(
            result.remarks,
            "NORTH RISER",
        )


    def test_explicit_confirmation_overrides_remarks(self):
        result = build_caw_report_data(
            caw_location(),
            dcva_assembly(
                remarks="CONF# 1111111"
            ),
            CONFIG,
            CawReportOptions(
                confirmation_number='CF0001'
            ),
        )

        self.assertEqual(
            result.confirmation_number,
            'CF0001',
        )


    def test_optional_caw_fields_are_supported(self):
        result = build_caw_report_data(
            caw_location(),
            dcva_assembly(),
            CONFIG,
            CawReportOptions(
                installation_type="Isolation",
                account_number='AC0001',
                meter_number='MT0001',
                supply_pressure="72",
                discharge_pressure="66",
                service_line_size='8"',
                y_strainer_installed=False,
                installation_status="replacement",
                date_installed="08/26/2026",
                installation_company='Example Co 02',
                installation_company_phone='202-555-0102',
            ),
        )

        self.assertEqual(
            result.installation_type,
            "Isolation",
        )
        self.assertEqual(
            result.account_number,
            'AC0001',
        )
        self.assertEqual(
            result.meter_number,
            'MT0001',
        )
        self.assertEqual(
            result.supply_pressure,
            "72",
        )
        self.assertEqual(
            result.discharge_pressure,
            "66",
        )
        self.assertEqual(
            result.service_line_size,
            '8"',
        )
        self.assertEqual(
            result.installation_status,
            "replacement",
        )


    def test_rpza_rv_is_preserved(self):
        assembly = dcva_assembly(
            assembly_type="R",
            cv1="9.0",
            rv="2.2",
            cv2="1.6",
        )

        result = build_caw_report_data(
            caw_location(),
            assembly,
            CONFIG,
        )

        self.assertEqual(
            result.rv,
            "2.2",
        )


    def test_non_caw_route_stops(self):
        with self.assertRaises(
            CawAdapterError
        ):
            build_caw_report_data(
                caw_location(form="G"),
                dcva_assembly(),
                CONFIG,
            )


if __name__ == "__main__":
    unittest.main()
