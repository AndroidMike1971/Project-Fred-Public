# All populated identities and identifiers in these fixtures are synthetic.
import unittest

from project_fred.generic_adapter import (
    GenericAdapterError,
    GenericReportOptions,
    TechnicianGaugeConfig,
    build_generic_report_data,
)
from project_fred.models import Assembly, Location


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


def generic_location(**changes):
    values = dict(
        customer='Example Site 01',
        address='101 Example St\nExample City 01, AR 00000',
        business_type="COMMERCIAL",
        form="G",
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


class GenericAdapterTests(unittest.TestCase):

    def test_builds_generic_report_data(self):
        result = build_generic_report_data(
            generic_location(),
            dcva_assembly(),
            CONFIG,
        )

        self.assertEqual(result.customer_name, 'Example Site 01')
        self.assertEqual(result.street, '101 Example St')
        self.assertEqual(result.city, 'Example City 01')
        self.assertEqual(result.state, "AR")
        self.assertEqual(result.postal_code, '00000')

        self.assertEqual(result.service_type, "F")
        self.assertEqual(result.assembly_type, "D")
        self.assertEqual(result.manufacturer, "WILKINS")
        self.assertEqual(result.model, "350ADA")
        self.assertEqual(result.serial_number, 'SYN001')

        self.assertEqual(result.cv1, "3.4")
        self.assertIsNone(result.rv)
        self.assertEqual(result.cv2, "1.2")

        self.assertEqual(result.remarks, "CONF# 1234567")

        self.assertEqual(result.tester_name, 'Test Tech 03')
        self.assertEqual(result.gauge_make, "Wilkins")
        self.assertEqual(result.signature_date, "08/26/2026")


    def test_defaults_to_containment(self):
        result = build_generic_report_data(
            generic_location(),
            dcva_assembly(),
            CONFIG,
        )

        self.assertEqual(
            result.installation_type,
            "Containment",
        )
        self.assertIsNone(result.supply_pressure)


    def test_per_report_options_are_supported(self):
        result = build_generic_report_data(
            generic_location(),
            dcva_assembly(),
            CONFIG,
            GenericReportOptions(
                installation_type="Isolation",
                supply_pressure="72 psi",
            ),
        )

        self.assertEqual(
            result.installation_type,
            "Isolation",
        )
        self.assertEqual(
            result.supply_pressure,
            "72 psi",
        )


    def test_rpza_rv_is_preserved(self):
        assembly = dcva_assembly(
            assembly_type="R",
            cv1="9.0",
            rv="2.2",
            cv2="1.6",
        )

        result = build_generic_report_data(
            generic_location(),
            assembly,
            CONFIG,
        )

        self.assertEqual(result.rv, "2.2")


    def test_non_generic_route_stops(self):
        with self.assertRaises(GenericAdapterError):
            build_generic_report_data(
                generic_location(form="C"),
                dcva_assembly(),
                CONFIG,
            )


    def test_unparseable_address_stops(self):
        with self.assertRaises(GenericAdapterError):
            build_generic_report_data(
                generic_location(
                    address='101 Example St'
                ),
                dcva_assembly(),
                CONFIG,
            )


if __name__ == "__main__":
    unittest.main()
