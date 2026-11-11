# All populated identities and identifiers in these fixtures are synthetic.
import unittest

from project_fred.twu_parser import (
    TwuParseError,
    parse_twu,
)


SAMPLE_TWU = """
Example City 06 BACKFLOW REPORT DATA
Municipality: TWU

==================================================
COMMON INFORMATION
==================================================

Customer / Name of PWS: Example Site 20
Service Address Line 1: 112 Example St
Service Address Line 2: Example City 06, AR 00000
Test Date: 08/29/2026
Reason for Test: ANNUAL
Gauge Use: POTABLE
Gauge Make / Model: WILKINS TK-9A
Gauge Serial Number: G00001
Gauge Accuracy Date: 02/17/2026

==================================================
ASSEMBLY 1
==================================================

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
Air Inlet Reading:
Air Inlet Condition:
Check Valve Reading:
Check Valve Condition:
Repairs Made and Materials Used: NONE
After-Repair Date:
After-Repair Time:
After-Repair First Check:
After-Repair Second Check:
After-Repair Relief Valve:
After-Repair Air Inlet:
After-Repair Check Valve:
REMARKS: NORTH RISER
TEST RESULT: PASS

==================================================
ASSEMBLY 2
==================================================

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
Air Inlet Reading:
Air Inlet Condition:
Check Valve Reading:
Check Valve Condition:
Repairs Made and Materials Used: NONE
After-Repair Date:
After-Repair Time:
After-Repair First Check:
After-Repair Second Check:
After-Repair Relief Valve:
After-Repair Air Inlet:
After-Repair Check Valve:
REMARKS:
TEST RESULT: PASS

==================================================
ASSEMBLY 3
==================================================

Assembly Type:
Manufacturer:
Model Number:
Size:
Serial Number:
Assembly Location:
Assembly Serves:

==================================================
TESTER INFORMATION
==================================================

Company Name: Example Co 01
Company Address Line 1: 113 Example St
Company Address Line 2: Example City 01, AR 00000
Company Phone: 202-555-0101
Licensed Tester: Test Tech 01
Tester License: T01
"""


class TwuParserTests(unittest.TestCase):

    def test_fail_remarks_preserve_supplied_spacing_and_duplicate_checks(self):
        for remark in ("  CV1 leaked", "CV1 leaked  ", "  CV1 leaked  ", "", "   "):
            with self.subTest(remark=remark):
                text = SAMPLE_TWU.replace("TEST RESULT: PASS", "TEST RESULT: FAIL", 1).replace(
                    "REMARKS: NORTH RISER", "REMARKS: " + remark)
                self.assertEqual(parse_twu(text).assemblies[0].remarks, remark)
                duplicate = text.replace("REMARKS: " + remark + "\n",
                                         ("REMARKS: " + remark + "\n") * 2, 1)
                self.assertEqual(parse_twu(duplicate).assemblies[0].remarks, remark)
                conflicting = text.replace("REMARKS: " + remark + "\n",
                                           "REMARKS: " + remark + "\nREMARKS: DIFFERENT\n", 1)
                with self.assertRaisesRegex(TwuParseError, "conflicting remarks"):
                    parse_twu(conflicting)

    def test_unmapped_hydraulic_and_retest_fields_reject_all_outcomes(self):
        for outcome in ("PASS", "FAIL", "UATT"):
            for label in ("After-Repair First Check Condition", "Retest Condition",
                          "Bypass Check Reading", "First Check Pressure",
                          "Second Check Pressure", "Relief Valve Pressure",
                          "Air Inlet Pressure", "Check Valve Pressure"):
                with self.subTest(outcome=outcome, label=label):
                    text = SAMPLE_TWU.replace("TEST RESULT: PASS", f"TEST RESULT: {outcome}", 1)
                    text = text.replace("REMARKS: NORTH RISER", f"{label}: 0\nREMARKS: NORTH RISER")
                    with self.assertRaisesRegex(TwuParseError, "unsupported hydraulic or retest"):
                        parse_twu(text)

    def test_unmapped_field_cannot_disappear_with_otherwise_empty_block(self):
        text = SAMPLE_TWU.replace("ASSEMBLY 3", "ASSEMBLY 3\nRetest Condition: LEAKED")
        with self.assertRaises(TwuParseError):
            parse_twu(text)

    def test_harmless_unknown_text_and_empty_unmapped_labels_remain_allowed(self):
        expected = parse_twu(SAMPLE_TWU)
        text = SAMPLE_TWU.replace("REMARKS: NORTH RISER",
                                  "Office Note: call office\nRetest Condition:\nREMARKS: NORTH RISER")
        self.assertEqual(parse_twu(text), expected)

    def test_conflicting_duplicate_recognized_assembly_fields(self):
        pairs = (("First Check Reading", "9.4", "3.2"),
                 ("Second Check Reading", "1.8", "0.6"),
                 ("Relief Valve Reading", "2.4", "1.6"),
                 ("First Check Condition", "CLOSED TIGHT", "LEAKED"),
                 ("Second Check Condition", "CLOSED TIGHT", "LEAKED"),
                 ("Relief Valve Condition", "OPENED", "DID NOT OPEN"),
                 ("Serial Number", 'SYN026', 'SYN003'),
                 ("Assembly Type", "RPBA", "DCVA"),
                 ("Manufacturer", "WILKINS", "AMES"),
                 ("REMARKS", "NORTH RISER", "SOUTH RISER"))
        for label, first, second in pairs:
            for a, b in ((first, second), (second, first)):
                with self.subTest(label=label, first=a):
                    text = SAMPLE_TWU.replace(f"{label}: {first}", f"{label}: {a}\n{label}: {b}", 1)
                    with self.assertRaisesRegex(TwuParseError, "conflicting"):
                        parse_twu(text)

    def test_identical_duplicates_preserve_parsed_values(self):
        from project_fred.twu_parser import ASSEMBLY_FIELDS
        expected = parse_twu(SAMPLE_TWU)
        lines = []
        for line in SAMPLE_TWU.splitlines():
            lines.append(line)
            if line.split(":", 1)[0].strip().lower() in ASSEMBLY_FIELDS:
                lines.append(line)
        self.assertEqual(parse_twu("\n".join(lines)), expected)

    def test_duplicate_comparison_does_not_reinterpret_readings(self):
        for first, second in (("9.4", "9.40"), ("9.4", ""), ("", "9.4")):
            with self.subTest(first=first, second=second):
                text = SAMPLE_TWU.replace("First Check Reading: 9.4",
                                          f"First Check Reading: {first}\nFirst Check Reading: {second}", 1)
                with self.assertRaisesRegex(TwuParseError, "conflicting first check reading"):
                    parse_twu(text)

    def test_duplicate_uatt_remarks_preserve_supplied_text(self):
        text = SAMPLE_TWU.replace("TEST RESULT: PASS", "TEST RESULT: UATT", 1).replace(
            "REMARKS: NORTH RISER", "REMARKS:  Assembly winterized  \nREMARKS:  Assembly winterized  ")
        self.assertEqual(parse_twu(text).assemblies[0].remarks, " Assembly winterized  ")
        with self.assertRaisesRegex(TwuParseError, "conflicting remarks"):
            parse_twu(text.replace("REMARKS:  Assembly winterized  ", "REMARKS: Site inaccessible", 1))

    def test_repairs_none_only_block_is_unused(self):
        text = SAMPLE_TWU.replace("ASSEMBLY 3", "ASSEMBLY 3\nRepairs Made and Materials Used: NONE")
        result = parse_twu(text)
        self.assertEqual(len(result.assemblies), 2)
        self.assertEqual(result.assemblies[0].repairs_made, "NONE")

    def test_each_other_recognized_field_keeps_block_populated(self):
        from project_fred.twu_parser import ASSEMBLY_FIELDS
        for label in ASSEMBLY_FIELDS:
            with self.subTest(label=label):
                text = (SAMPLE_TWU.split("ASSEMBLY 3", 1)[0]
                        + f"ASSEMBLY 3\n{label}: actual\nTESTER INFORMATION"
                        + SAMPLE_TWU.split("TESTER INFORMATION", 1)[1])
                self.assertEqual(len(parse_twu(text).assemblies), 3)

    def test_unused_detection_does_not_mutate_source_or_reject_harmless_labels(self):
        from copy import deepcopy
        from project_fred.twu_parser import TwuAssemblySource
        assembly = TwuAssemblySource(assembly_number=4, repairs_made="NONE")
        before = deepcopy(assembly)
        self.assertFalse(assembly.has_source_data())
        self.assertEqual(assembly, before)
        text = SAMPLE_TWU.replace("ASSEMBLY 3", "ASSEMBLY 3\nOffice Note: call office\nRepairs Made and Materials Used: NONE")
        self.assertEqual(len(parse_twu(text).assemblies), 2)

    def test_unused_filter_preserves_unsupported_and_duplicate_rejection(self):
        for line in ("Retest Condition: LEAKED", "After-Repair First Check Condition: LEAKED",
                     "Bypass Check Reading: 0", "Serial Number: A\nSerial Number: B",
                     "Repairs Made and Materials Used: NONE\nRepairs Made and Materials Used: REPAIRED"):
            with self.subTest(line=line):
                with self.assertRaises(TwuParseError):
                    parse_twu(SAMPLE_TWU.replace("ASSEMBLY 3", "ASSEMBLY 3\n" + line))

    def test_outcome_normalization_and_verbatim_uatt_reason(self):
        for alias in ("UATT", "UTT", "UNABLE TO TEST", " uatt "):
            with self.subTest(alias=alias):
                text = SAMPLE_TWU.replace("TEST RESULT: PASS", f"TEST RESULT: {alias}", 1).replace(
                    "REMARKS: NORTH RISER", "REMARKS:  Water shut off: site supply unavailable  ",
                )
                report = parse_twu(text)
                self.assertEqual(report.assemblies[0].test_result, "UATT")
                self.assertEqual(report.assemblies[0].remarks, " Water shut off: site supply unavailable  ")
                self.assertEqual(report.assemblies[1].test_result, "PASS")
        result = parse_twu(SAMPLE_TWU.replace("TEST RESULT: PASS", "TEST RESULT: FAIL", 1))
        self.assertEqual(result.assemblies[0].test_result, "FAIL")

    def test_conflicting_duplicate_outcomes_rejected(self):
        for first, second in (("PASS", "UATT"), ("UATT", "FAIL"), ("UTT", "PASS")):
            with self.subTest(first=first, second=second):
                text = SAMPLE_TWU.replace("TEST RESULT: PASS",
                                          f"TEST RESULT: {first}\nTEST RESULT: {second}", 1)
                with self.assertRaises(TwuParseError):
                    parse_twu(text)
        result = parse_twu(SAMPLE_TWU.replace("TEST RESULT: PASS",
                                            "TEST RESULT: UTT\nTEST RESULT: UNABLE TO TEST", 1))
        self.assertEqual(result.assemblies[0].test_result, "UATT")
        with self.assertRaisesRegex(TwuParseError, "conflicting Test Result"):
            parse_twu(SAMPLE_TWU.replace("TEST RESULT: PASS",
                                        "TEST RESULT: PASS\nTEST RESULT:\nTEST RESULT: FAIL", 1))


    def test_uatt_rejects_unmapped_hydraulic_and_retest_labels(self):
        for field in ("After-Repair First Check Condition", "Bypass Check Reading", "Retest Condition"):
            with self.subTest(field=field):
                text = SAMPLE_TWU.replace("TEST RESULT: PASS", "TEST RESULT: UATT", 1).replace(
                    "REMARKS: NORTH RISER", f"{field}: 0\nREMARKS: Assembly winterized",
                )
                with self.assertRaises(TwuParseError):
                    parse_twu(text)

    def test_parses_common_information(self):
        result = parse_twu(SAMPLE_TWU)
        self.assertEqual(result.municipality, "TWU")
        self.assertEqual(result.customer_name, 'Example Site 20')
        self.assertEqual(result.service_address_line1, '112 Example St')
        self.assertEqual(result.service_address_line2, 'Example City 06, AR 00000')
        self.assertEqual(result.reason_for_test, "ANNUAL")
        self.assertEqual(result.gauge_use, "POTABLE")
        self.assertEqual(result.gauge_serial_number, 'G00001')

    def test_parses_multiple_assemblies_and_ignores_empty_blocks(self):
        result = parse_twu(SAMPLE_TWU)
        self.assertEqual(len(result.assemblies), 2)
        first = result.assemblies[0]
        second = result.assemblies[1]
        self.assertEqual(first.assembly_number, 1)
        self.assertEqual(first.assembly_type, "RPBA")
        self.assertEqual(first.serial_number, 'SYN026')
        self.assertEqual(first.relief_valve_reading, "2.4")
        self.assertEqual(first.remarks, "NORTH RISER")
        self.assertEqual(first.test_result, "PASS")
        self.assertEqual(second.assembly_number, 2)
        self.assertEqual(second.assembly_type, "DCVA")
        self.assertEqual(second.serial_number, 'SYN027')

    def test_preserves_installation_and_condition_values(self):
        result = parse_twu(SAMPLE_TWU)
        first = result.assemblies[0]
        self.assertEqual(first.code_compliant, "YES")
        self.assertEqual(first.auxiliary_supply, "NO")
        self.assertEqual(first.first_check_condition, "CLOSED TIGHT")
        self.assertEqual(first.second_check_condition, "CLOSED TIGHT")
        self.assertEqual(first.relief_valve_condition, "OPENED")

    def test_parses_tester_information(self):
        result = parse_twu(SAMPLE_TWU)
        self.assertEqual(result.company_name, 'Example Co 01')
        self.assertEqual(result.company_phone, '202-555-0101')
        self.assertEqual(result.licensed_tester, 'Test Tech 01')
        self.assertEqual(result.tester_license, 'T01')

    def test_wrong_municipality_stops(self):
        with self.assertRaises(TwuParseError):
            parse_twu(
                SAMPLE_TWU.replace(
                    "Municipality: TWU",
                    "Municipality: CAW",
                )
            )

    def test_missing_municipality_stops(self):
        with self.assertRaises(TwuParseError):
            parse_twu(
                SAMPLE_TWU.replace(
                    "Municipality: TWU",
                    "",
                )
            )

    def test_untouched_choice_hints_are_not_treated_as_data(self):
        text = SAMPLE_TWU.replace(
            "Reason for Test: ANNUAL",
            "Reason for Test: ANNUAL / NEW INSTALL / REPLACEMENT",
        ).replace(
            "Gauge Use: POTABLE",
            "Gauge Use: POTABLE / NON-POTABLE",
        )
        result = parse_twu(text)
        self.assertEqual(result.reason_for_test, "")
        self.assertEqual(result.gauge_use, "")


if __name__ == "__main__":
    unittest.main()
