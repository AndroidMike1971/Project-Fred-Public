# All populated identities and identifiers in these fixtures are synthetic.
import unittest

from project_fred.conway_adapter import (
    ConwayAdapterError,
    ConwayReportOptions,
    ConwayTechnicianConfig,
    build_conway_report_data,
)
from project_fred.models import Assembly, Location


CONFIG = ConwayTechnicianConfig(
    tester_name='Test Tech 01',
    att_number='T01',
    tester_phone='202-555-0101',
    gauge_calibration_date="02/17/2026",
)


def conway_location(**changes):
    values = dict(
        customer='Example Site 01',
        address='101 Example St\nExample City 02, AR 00000',
        business_type="COMMERCIAL",
        form="CC",
        date="08/29/2026",
        time="0800am",
    )

    values.update(changes)
    return Location(**values)


def dcva_assembly(**changes):
    values = dict(
        service_type="F",
        assembly_type="D",
        make="AMES",
        model="C300",
        size='4"',
        serial_number='SYN006',
        location="RISER ROOM",
        height='18"',
        freeze_protection="IB",

        cv1="2.8",
        rv="",
        cv2="3.8",

        remarks="NORTH RISER",
    )

    values.update(changes)
    return Assembly(**values)


class ConwayAdapterTests(unittest.TestCase):
    def test_approved_failures_preserve_source_and_default_flood_yes(self):
        cases = (
            ("D", "0.8", "", "1.4"), ("D", "1.4", "", "0.8"),
            ("R", "5.0", "2.2", "1.2"), ("R", "7.6", "2.5", "0.8"),
            ("R", "7.6", "1.5", "1.2"), ("R", "7.6", "DNO", "1.2"),
            ("R", "4.8", "", "1.2"),
        )
        for kind, cv1, rv, cv2 in cases:
            with self.subTest(kind=kind, cv1=cv1, rv=rv, cv2=cv2):
                metadata = (dict(rpza_branch_state="NOT_APPLICABLE",
                                 rpza_branch_reason="CV1_FAILED") if cv1 == "4.8" else {})
                remark = "CV1 failed; CONF #123" if cv1 == "4.8" else "Supplied failure explanation."
                assembly = dcva_assembly(assembly_type=kind, cv1=cv1, rv=rv,
                                         cv2=cv2, remarks=remark)
                for flood in (None, True):
                    result = build_conway_report_data(
                        conway_location(), assembly, CONFIG,
                        ConwayReportOptions(flood_protection=flood), result="FAIL", **metadata)
                    self.assertFalse(result.passed)
                    self.assertTrue(result.flood_protection)
                    self.assertEqual((result.cv1, result.rv, result.cv2), (cv1, rv or None, cv2))
                    self.assertEqual(assembly.rv, rv)
                    self.assertEqual(result.remarks, remark)
                    self.assertEqual(result.rpza_branch_state, metadata.get("rpza_branch_state"))
                    self.assertEqual(result.rpza_branch_reason, metadata.get("rpza_branch_reason"))
                with self.assertRaisesRegex(ConwayAdapterError, "explicit No"):
                    build_conway_report_data(
                        conway_location(), assembly, CONFIG,
                        ConwayReportOptions(flood_protection=False), result="FAIL", **metadata)

    def test_fail_rejects_missing_and_confirmation_only_remarks(self):
        for remark in ("", " ", "CONF #123", "CAW CONF #123", "Conway Corp Confirmation: 123",
                       "Confirmation No. 123", "CONF NUMBER 123", "CONF: #123"):
            with self.subTest(remark=remark), self.assertRaisesRegex(ConwayAdapterError, "remark"):
                build_conway_report_data(conway_location(),
                    dcva_assembly(cv1="0.8", remarks=remark), CONFIG, result="FAIL")

    def test_fail_rejects_unreviewed_combinations_and_invalid_readings(self):
        for changes in (dict(cv1="0.8", cv2="0.8"), dict(cv1="0.8", rv="1.0"),
                        dict(cv1="NaN"), dict(cv2=""),
                        dict(assembly_type="R", cv1="7.6", rv="", cv2="1.2"),
                        dict(assembly_type="R", cv1="4.8", rv="", cv2="1.2"),
                        dict(assembly_type="R", cv1="7.6", rv="DNO", cv2="0.8")):
            with self.subTest(changes=changes), self.assertRaises(ConwayAdapterError):
                build_conway_report_data(conway_location(), dcva_assembly(**changes), CONFIG,
                                         result="FAIL")

    def test_pass_preserves_optional_flood_and_remarks(self):
        for flood in (None, False, True):
            result = build_conway_report_data(conway_location(), dcva_assembly(), CONFIG,
                                             ConwayReportOptions(flood_protection=flood))
            self.assertTrue(result.passed)
            self.assertIs(result.flood_protection, flood)
            self.assertEqual(result.remarks, "NORTH RISER")

    def test_fail_does_not_remap_oe(self):
        result = build_conway_report_data(conway_location(),
            dcva_assembly(cv1="0.8", freeze_protection="OE"), CONFIG, result="FAIL")
        self.assertEqual(result.freeze_protection, "OE")


    def test_builds_conway_report_data(self):
        result = build_conway_report_data(
            conway_location(),
            dcva_assembly(),
            CONFIG,
        )

        self.assertEqual(
            result.customer_name,
            'Example Site 01',
        )

        self.assertEqual(
            result.service_address,
            '101 Example St, Example City 02, AR 00000',
        )

        self.assertEqual(
            result.manufacturer,
            "AMES",
        )
        self.assertEqual(
            result.model,
            "C300",
        )
        self.assertEqual(
            result.serial_number,
            'SYN006',
        )
        self.assertEqual(
            result.application_type,
            "fire",
        )

        self.assertEqual(
            result.tester_name,
            'Test Tech 01',
        )
        self.assertEqual(
            result.signature_name,
            'Test Tech 01',
        )
        self.assertEqual(
            result.gauge_calibration_date,
            "02/17/2026",
        )

        self.assertEqual(
            result.remarks,
            "NORTH RISER",
        )


    def test_fire_service_maps_to_fire(self):
        result = build_conway_report_data(
            conway_location(
                business_type="WAREHOUSE"
            ),
            dcva_assembly(
                service_type="F"
            ),
            CONFIG,
        )

        self.assertEqual(
            result.application_type,
            "fire",
        )


    def test_irrigation_service_maps_to_irrigation(self):
        result = build_conway_report_data(
            conway_location(
                business_type="APARTMENTS"
            ),
            dcva_assembly(
                service_type="I"
            ),
            CONFIG,
        )

        self.assertEqual(
            result.application_type,
            "irrigation",
        )


    def test_domestic_exact_business_type_is_supported(self):
        result = build_conway_report_data(
            conway_location(
                business_type="COMMERCIAL"
            ),
            dcva_assembly(
                service_type="D"
            ),
            CONFIG,
        )

        self.assertEqual(
            result.application_type,
            "commercial",
        )


    def test_ambiguous_domestic_application_stops(self):
        with self.assertRaises(
            ConwayAdapterError
        ):
            build_conway_report_data(
                conway_location(
                    business_type="WAREHOUSE"
                ),
                dcva_assembly(
                    service_type="D"
                ),
                CONFIG,
            )


    def test_explicit_application_overrides_source_mapping(self):
        result = build_conway_report_data(
            conway_location(
                business_type="WAREHOUSE"
            ),
            dcva_assembly(
                service_type="D"
            ),
            CONFIG,
            ConwayReportOptions(
                application_type="industrial"
            ),
        )

        self.assertEqual(
            result.application_type,
            "industrial",
        )


    def test_optional_conway_fields_are_supported(self):
        result = build_conway_report_data(
            conway_location(),
            dcva_assembly(),
            CONFIG,
            ConwayReportOptions(
                account_number='AC0001',
                meter_number='MT0001',
                customer_phone='202-555-0103',
                supply_pressure="72",
                discharge_pressure="66",
                flood_protection=True,
                new_installation=False,
                installation_company='Example Co 02',
                installer_name='Test Tech 02',
                date_installed="08/29/2026",
            ),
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
            result.customer_phone,
            '202-555-0103',
        )
        self.assertEqual(
            result.supply_pressure,
            "72",
        )
        self.assertEqual(
            result.discharge_pressure,
            "66",
        )
        self.assertTrue(
            result.flood_protection
        )
        self.assertFalse(
            result.new_installation
        )
        self.assertEqual(
            result.installation_company,
            'Example Co 02',
        )
        self.assertEqual(
            result.installer_name,
            'Test Tech 02',
        )
        self.assertEqual(
            result.date_installed,
            "08/29/2026",
        )


    def test_rpza_rv_is_preserved(self):
        assembly = dcva_assembly(
            service_type="D",
            assembly_type="R",
            cv1="9.4",
            rv="2.4",
            cv2="1.8",
        )

        result = build_conway_report_data(
            conway_location(),
            assembly,
            CONFIG,
        )

        self.assertEqual(
            result.rv,
            "2.4",
        )


    def test_non_conway_route_stops(self):
        with self.assertRaises(
            ConwayAdapterError
        ):
            build_conway_report_data(
                conway_location(
                    form="G"
                ),
                dcva_assembly(),
                CONFIG,
            )


if __name__ == "__main__":
    unittest.main()
