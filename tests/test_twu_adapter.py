# All populated identities and identifiers in these fixtures are synthetic.
import unittest

from project_fred.twu_adapter import (
    TwuAdapterError,
    adapt_twu,
)
from project_fred.twu_parser import (
    TwuAssemblySource,
    TwuSourceData,
)
from project_fred.twu_pdf import normalize_twu_reading, validate_twu_performance


def base_source(**changes):
    source = TwuSourceData(
        municipality="TWU",
        customer_name='Example Site 20',
        service_address_line1='112 Example St',
        service_address_line2='Example City 06, AR 00000',
        test_date="08/29/2026",
        reason_for_test="ANNUAL",
        gauge_use="POTABLE",
        gauge_make_model="WILKINS TK-9A",
        gauge_serial_number='G00001',
        gauge_accuracy_date="02/17/2026",
        company_name='Example Co 01',
        company_address_line1='113 Example St',
        company_address_line2='Example City 01, AR 00000',
        company_phone='202-555-0101',
        licensed_tester='Test Tech 01',
        tester_license='T01',
    )

    for key, value in changes.items():
        setattr(source, key, value)

    return source


def dcva(**changes):
    assembly = TwuAssemblySource(
        assembly_number=1,
        assembly_type="DCVA",
        manufacturer="AMES",
        model_number="C300",
        size='4"',
        serial_number='SYN025',
        assembly_location="PUMP ROOM",
        assembly_serves="FIRE",
        code_compliant="YES",
        auxiliary_supply="NO",
        initial_date="08/29/2026",
        initial_time="1145",
        first_check_reading="2.8",
        first_check_condition="CLOSED TIGHT",
        second_check_reading="3.8",
        second_check_condition="CLOSED TIGHT",
        repairs_made="NONE",
        remarks="",
        test_result="PASS",
    )

    for key, value in changes.items():
        setattr(assembly, key, value)

    return assembly


def rpba(**changes):
    assembly = TwuAssemblySource(
        assembly_number=1,
        assembly_type="RPBA",
        manufacturer="WILKINS",
        model_number="975XL",
        size='2"',
        serial_number='SYN026',
        assembly_location="RISER ROOM",
        assembly_serves="DOMESTIC",
        code_compliant="YES",
        auxiliary_supply="NO",
        initial_date="08/29/2026",
        initial_time="1130",
        first_check_reading="9.4",
        first_check_condition="CLOSED TIGHT",
        second_check_reading="1.8",
        second_check_condition="CLOSED TIGHT",
        relief_valve_reading="2.4",
        relief_valve_condition="OPENED",
        repairs_made="NONE",
        remarks="NORTH RISER",
        test_result="PASS",
    )

    for key, value in changes.items():
        setattr(assembly, key, value)

    return assembly


def cv1_termination(**changes):
    values = dict(
        test_result="FAIL", first_check_reading="3.2",
        first_check_condition="LEAKED", second_check_reading="1.6",
        second_check_condition="CLOSED TIGHT", relief_valve_reading="",
        relief_valve_condition="", repairs_made="NONE",
        remarks="CV1 BELOW 5 PSI MINIMUM",
    )
    values.update(changes)
    return rpba(**values)


def numeric_rv_fail(**changes):
    values = dict(test_result="FAIL", first_check_reading="8.0",
                  second_check_reading="1.6", relief_valve_reading="1.6", remarks="")
    values.update(changes)
    return rpba(**values)


def uatt_assembly(kind="RPBA", **changes):
    values = dict(test_result="UATT", first_check_reading="", first_check_condition="",
                  second_check_reading="", second_check_condition="", relief_valve_reading="",
                  relief_valve_condition="", remarks="Assembly winterized", repairs_made="NONE")
    values.update(changes)
    return (rpba if kind == "RPBA" else dcva)(**values)


def dcva_combined(**changes):
    values = dict(test_result="FAIL", first_check_reading="0.6", first_check_condition="LEAKED",
                  second_check_reading="0.6", second_check_condition="LEAKED", remarks="")
    values.update(changes)
    return dcva(**values)


def numeric_rv_cv2_fail(**changes):
    values = dict(second_check_reading="0.6", second_check_condition="LEAKED")
    values.update(changes)
    return numeric_rv_fail(**values)


def rpba_combined(**changes):
    values = dict(second_check_reading="0.6", second_check_condition="LEAKED", remarks="")
    values.update(changes)
    return cv1_termination(**values)


def pressure_difference_fail(**changes):
    values = dict(test_result="FAIL", first_check_reading="5.0",
                  second_check_reading="1.6", relief_valve_reading="2.1", remarks="")
    values.update(changes)
    return rpba(**values)


class TwuAdapterTests(unittest.TestCase):

    def test_single_date_accepts_existing_formats_without_source_mutation(self):
        from copy import deepcopy
        for factory in (rpba, dcva, cv1_termination, uatt_assembly):
            for common in ("08/29/2026", "8/29/26"):
                for individual in ("", "08/29/2026", "8/29/26"):
                    with self.subTest(factory=factory.__name__, common=common, individual=individual):
                        source = base_source(test_date=common)
                        source.assemblies = [factory(initial_date=individual)]
                        before = deepcopy(source)
                        reports = adapt_twu(source)
                        self.assertEqual(reports[0].initial_date, individual or common)
                        self.assertEqual(source, before)

    def test_conflicting_or_invalid_inspection_dates_reject_without_mutation(self):
        from copy import deepcopy
        for factory in (rpba, dcva, cv1_termination, uatt_assembly):
            for common, individual in (("08/29/2026", "08/30/2026"),
                                       ("08/29/2026", "08/29/1926"),
                                       ("08/29/2026", "2026-08-29"),
                                       ("08/29/2026", "02/30/2026"),
                                       ("", "08/29/2026"), ("2026-08-29", "08/29/2026")):
                with self.subTest(factory=factory.__name__, common=common, individual=individual):
                    source = base_source(test_date=common)
                    source.assemblies = [factory(initial_date=individual)]
                    before = deepcopy(source)
                    with self.assertRaises(TwuAdapterError):
                        adapt_twu(source)
                    self.assertEqual(source, before)

    def test_populated_auxiliary_and_retest_fields_rejected_for_every_outcome(self):
        from copy import deepcopy
        fields = ("air_inlet_reading", "air_inlet_condition", "check_valve_reading",
                  "check_valve_condition", "after_repair_date", "after_repair_time",
                  "after_repair_first_check", "after_repair_second_check",
                  "after_repair_relief_valve", "after_repair_air_inlet", "after_repair_check_valve")
        for factory in (rpba, dcva, cv1_termination, uatt_assembly):
            for field in fields:
                with self.subTest(factory=factory.__name__, field=field):
                    source = base_source()
                    source.assemblies = [factory(**{field: "0"})]
                    before = deepcopy(source)
                    with self.assertRaises(TwuAdapterError):
                        adapt_twu(source)
                    self.assertEqual(source, before)

    def test_pressure_difference_admission_preserves_readings_and_remarks(self):
        from decimal import Decimal

        for first, rv, second, difference in (
            ("5.0", "2.1", "1.6", "2.9"), ("6.0", "3.1", "1.6", "2.9"),
            ("5.5", "2.6", "1.6", "2.9"), ("5.0", "2.5", "1.0", "2.5"),
            ("5.00", "3.00", "1.6", "2"),
        ):
            for remark in ("", "   ", "Assembly Failed", "  Pressure difference below minimum  "):
                with self.subTest(first=first, rv=rv, second=second, remark=remark):
                    source = base_source()
                    assembly = pressure_difference_fail(first_check_reading=first,
                        relief_valve_reading=rv, second_check_reading=second, remarks=remark)
                    source.assemblies = [assembly]
                    before = vars(assembly).copy()
                    report = adapt_twu(source)[0]
                    self.assertEqual(validate_twu_performance(report), "RPBA_PRESSURE_DIFFERENCE_FAIL")
                    self.assertEqual(report.outcome, "FAIL")
                    self.assertFalse(report.passed)
                    self.assertEqual((report.first_check, report.second_check, report.relief_valve),
                                     (first, second, rv))
                    self.assertEqual(Decimal(report.first_check) - Decimal(report.relief_valve), Decimal(difference))
                    self.assertEqual(report.remarks, remark)
                    self.assertEqual(vars(assembly), before)

    def test_pressure_difference_rejects_unapproved_source_states(self):
        changes = []
        invalid_numbers = ("", "abc", "NaN", "sNaN", "Infinity", "-Infinity")
        for field, values in (
            ("first_check_reading", ("4.9", "-0.5") + invalid_numbers),
            ("second_check_reading", ("0.9", "-0.5") + invalid_numbers),
            ("relief_valve_reading", ("2.0", "DNO") + invalid_numbers),
            ("first_check_condition", ("", "LEAKED", 'SYN003')),
            ("second_check_condition", ("", "LEAKED", 'SYN003')),
            ("relief_valve_condition", ("", "DID NOT OPEN", 'SYN003')),
            ("test_result", ("PASS", "UATT")),
            ("repairs_made", ("", "REPAIRED")),
            ("remarks", ("FAIL", "FAILED", "NONE", "N/A", "NA", "UNKNOWN", "123", "TWU CONF #123")),
        ):
            changes.extend({field: value} for value in values)
        for field in (
            "air_inlet_reading", "air_inlet_condition", "check_valve_reading", "check_valve_condition",
            "after_repair_date", "after_repair_time", "after_repair_first_check", "after_repair_second_check",
            "after_repair_relief_valve", "after_repair_air_inlet", "after_repair_check_valve",
        ):
            changes.append({field: "0"})
        # Failed CV1 with a numeric RV or DNO remains outside approved termination.
        changes.extend([
            dict(first_check_reading="4.9", first_check_condition="LEAKED"),
            dict(first_check_reading="4.9", first_check_condition="LEAKED", relief_valve_reading="DNO"),
            dict(second_check_reading="0.6", second_check_condition="LEAKED"),
        ])
        for change in changes:
            with self.subTest(change=change):
                source = base_source()
                source.assemblies = [pressure_difference_fail(**change)]
                before = vars(source.assemblies[0]).copy()
                with self.assertRaises(TwuAdapterError):
                    adapt_twu(source)
                self.assertEqual(vars(source.assemblies[0]), before)

    def test_pressure_difference_boundaries_and_negative_rv_keep_existing_classifications(self):
        for first, rv, result, expected, effective_rv in (
            ("5.0", "2.0", "PASS", "PASS", "2.0"),
            ("5.1", "2.0", "PASS", "PASS", "2.0"),
            ("5.0", "-0.5", "FAIL", "RPBA_NUMERIC_RV_FAIL", "0"),
            ("5.0", "1.9", "FAIL", "RPBA_NUMERIC_RV_FAIL", "1.9"),
        ):
            with self.subTest(first=first, rv=rv, result=result):
                source = base_source()
                source.assemblies = [pressure_difference_fail(first_check_reading=first,
                    relief_valve_reading=rv, test_result=result)]
                report = adapt_twu(source)[0]
                self.assertEqual(report.relief_valve, effective_rv)
                self.assertEqual(validate_twu_performance(report), expected)
                self.assertEqual(source.assemblies[0].relief_valve_reading, rv)

    def test_numeric_rv_cv2_admission_boundaries_and_source_integrity(self):
        from decimal import Decimal

        for first, second, rv, effective_second, effective_rv in (
            ("8.0", "0.6", "1.6", "0.6", "1.6"), ("8.0", "0.9", "1.6", "0.9", "1.6"),
            ("8.0", "0.6", "1.9", "0.6", "1.9"), ("8.0", "-0.5", "1.6", "0", "1.6"),
            ("8.0", "0.6", "-0.5", "0.6", "0"), ("5.0", "0.6", "1.9", "0.6", "1.9"),
        ):
            for remark in ("", "CV2 leaked and RV opened below minimum", "  RV and CV2 failed  "):
                with self.subTest(first=first, second=second, rv=rv, remark=remark):
                    source = base_source()
                    source.assemblies = [numeric_rv_cv2_fail(first_check_reading=first,
                        second_check_reading=second, relief_valve_reading=rv, remarks=remark)]
                    before = vars(source.assemblies[0]).copy()
                    report = adapt_twu(source)[0]
                    self.assertEqual(validate_twu_performance(report), "RPBA_NUMERIC_RV_CV2_FAIL")
                    self.assertEqual(report.outcome, "FAIL")
                    self.assertFalse(report.passed)
                    self.assertEqual(report.first_check, first)
                    self.assertEqual(report.second_check, effective_second)
                    self.assertEqual(report.relief_valve, effective_rv)
                    self.assertEqual(report.remarks, remark)
                    self.assertGreaterEqual(Decimal(report.first_check) - Decimal(report.relief_valve), Decimal("3.0"))
                    if first == "8.0" and rv == "1.6":
                        self.assertEqual(Decimal(report.first_check) - Decimal(report.relief_valve), Decimal("6.4"))
                    self.assertEqual(vars(source.assemblies[0]), before)

    def test_numeric_rv_cv2_rejects_unapproved_source_states(self):
        changes = []
        for field, values in (
            ("first_check_reading", ("4.9", "4.5", "", "abc", "NaN", "sNaN", "Infinity", "-Infinity")),
            ("second_check_reading", ("1.0", "", "abc", "NaN", "sNaN", "Infinity", "-Infinity")),
            ("relief_valve_reading", ("2.0", "2.1", "", "abc", "NaN", "sNaN", "Infinity", "-Infinity", "DNO")),
            ("first_check_condition", ("", "LEAKED", 'SYN003')),
            ("second_check_condition", ("", "CLOSED TIGHT", 'SYN003')),
            ("relief_valve_condition", ("", "DID NOT OPEN", 'SYN003')),
            ("test_result", ("PASS", "UATT")),
            ("repairs_made", ("", "REPAIRED")),
            ("remarks", ("FAIL", "FAILED", "NONE", "N/A", "NA", "UNKNOWN", "123", "TWU CONF #123")),
        ):
            changes.extend({field: value} for value in values)
        for field in (
            "air_inlet_reading", "air_inlet_condition", "check_valve_reading", "check_valve_condition",
            "after_repair_date", "after_repair_time", "after_repair_first_check", "after_repair_second_check",
            "after_repair_relief_valve", "after_repair_air_inlet", "after_repair_check_valve",
        ):
            changes.append({field: "0"})
        for change in changes:
            with self.subTest(change=change):
                source = base_source()
                source.assemblies = [numeric_rv_cv2_fail(**change)]
                with self.assertRaises(TwuAdapterError):
                    adapt_twu(source)


    def test_all_approved_fail_cases_preserve_brief_technician_remarks(self):
        cases = [
            (cv1_termination(), "RPBA_CV1_TERMINATION_FAIL"),
            (rpba_combined(), "RPBA_CV1_CV2_FAIL"),
            (numeric_rv_fail(), "RPBA_NUMERIC_RV_FAIL"),
            (numeric_rv_cv2_fail(), "RPBA_NUMERIC_RV_CV2_FAIL"),
            (dcva_combined(), "DCVA_CV1_CV2_FAIL"),
            (dcva(test_result="FAIL", first_check_reading="0.6",
                  first_check_condition="LEAKED"), "DCVA_CV1_FAIL"),
            (dcva(test_result="FAIL", second_check_reading="0.6",
                  second_check_condition="LEAKED"), "DCVA_CV2_FAIL"),
            (rpba(test_result="FAIL", second_check_reading="0.6",
                  second_check_condition="LEAKED"), "RPBA_CV2_FAIL"),
            (rpba(test_result="FAIL", relief_valve_reading="DNO",
                  relief_valve_condition=""), "RPBA_DNO_CV2_PASS"),
            (rpba(test_result="FAIL", relief_valve_reading="DNO", relief_valve_condition="",
                  second_check_reading="0.6", second_check_condition="LEAKED"), "RPBA_DNO_CV2_FAIL"),
        ]
        for assembly, expected in cases:
            for remark in ("Assembly Failed", "  Assembly Failed  "):
                with self.subTest(case=expected, remark=remark):
                    assembly.remarks = remark
                    source = base_source()
                    source.assemblies = [assembly]
                    report = adapt_twu(source)[0]
                    self.assertEqual(validate_twu_performance(report), expected)
                    self.assertEqual(report.remarks, remark)

    def test_rpba_combined_admission_boundaries_and_source_integrity(self):
        for first, second, effective_first, effective_second in (
            ("3.2", "0.6", "3.2", "0.6"), ("4.9", "0.6", "4.9", "0.6"),
            ("0.6", "0.9", "0.6", "0.9"), ("-0.5", "0.6", "0", "0.6"),
            ("0.6", "-0.5", "0.6", "0"), ("-0.5", "-0.5", "0", "0"),
        ):
            for remark in ("", "Assembly Failed", "Both checks leaked", "CV1 and CV2 failed", "  Assembly Failed  "):
                with self.subTest(first=first, second=second, remark=remark):
                    source = base_source()
                    source.assemblies = [rpba_combined(first_check_reading=first,
                                                      second_check_reading=second, remarks=remark)]
                    before = vars(source.assemblies[0]).copy()
                    report = adapt_twu(source)[0]
                    self.assertEqual(validate_twu_performance(report), "RPBA_CV1_CV2_FAIL")
                    self.assertEqual(report.outcome, "FAIL")
                    self.assertFalse(report.passed)
                    self.assertEqual(report.first_check, effective_first)
                    self.assertEqual(report.second_check, effective_second)
                    self.assertEqual(report.remarks, remark)
                    self.assertEqual(vars(source.assemblies[0]), before)

    def test_rpba_combined_rejects_unapproved_source_variants(self):
        changes = []
        for field, values in (
            ("first_check_reading", ("5.0", "", "abc", "NaN", "sNaN", "Infinity", "-Infinity")),
            ("second_check_reading", ("1.0", "", "abc", "NaN", "sNaN", "Infinity", "-Infinity")),
            ("first_check_condition", ("", "CLOSED TIGHT", 'SYN003')),
            ("second_check_condition", ("", "CLOSED TIGHT", 'SYN003')),
            ("relief_valve_reading", ("0", "-0.5", "1.6", "DNO", "NaN")),
            ("relief_valve_condition", ("OPENED", "DID NOT OPEN", 'SYN003')),
            ("test_result", ("PASS", "UATT")),
            ("repairs_made", ("", "REPAIRED")),
            ("remarks", ("FAIL", "FAILED", "NONE", "N/A", "NA", "UNKNOWN", "123", "TWU CONF #123")),
        ):
            changes.extend({field: value} for value in values)
        for field in (
            "air_inlet_reading", "air_inlet_condition", "check_valve_reading", "check_valve_condition",
            "after_repair_date", "after_repair_time", "after_repair_first_check", "after_repair_second_check",
            "after_repair_relief_valve", "after_repair_air_inlet", "after_repair_check_valve",
        ):
            changes.append({field: "0"})
        for change in changes:
            with self.subTest(change=change):
                source = base_source()
                source.assemblies = [rpba_combined(**change)]
                with self.assertRaises(TwuAdapterError):
                    adapt_twu(source)


    def test_dcva_combined_admission_boundaries_and_source_integrity(self):
        for first, second, effective_first, effective_second in (
            ("0.6", "0.6", "0.6", "0.6"), ("0.9", "0.6", "0.9", "0.6"),
            ("0.6", "0.9", "0.6", "0.9"), ("-0.5", "0.6", "0", "0.6"),
            ("0.6", "-0.5", "0.6", "0"), ("-0.5", "-0.5", "0", "0"),
        ):
            for remark in ("", "Both checks leaked below minimum", "  CV1 and CV2 leaked  "):
                with self.subTest(first=first, second=second, remark=remark):
                    source = base_source()
                    source.assemblies = [dcva_combined(first_check_reading=first,
                                                      second_check_reading=second, remarks=remark)]
                    before = vars(source.assemblies[0]).copy()
                    report = adapt_twu(source)[0]
                    self.assertEqual(validate_twu_performance(report), "DCVA_CV1_CV2_FAIL")
                    self.assertEqual(report.outcome, "FAIL")
                    self.assertFalse(report.passed)
                    self.assertEqual(report.first_check, effective_first)
                    self.assertEqual(report.second_check, effective_second)
                    self.assertEqual(report.remarks, remark)
                    self.assertEqual(vars(source.assemblies[0]), before)

    def test_dcva_combined_rejects_unapproved_source_variants(self):
        changes = []
        for field, values in (
            ("first_check_reading", ("1.0", "", "abc", "NaN", "sNaN", "Infinity", "-Infinity")),
            ("second_check_reading", ("1.0", "", "abc", "NaN", "sNaN", "Infinity", "-Infinity")),
            ("first_check_condition", ("", "CLOSED TIGHT", 'SYN003')),
            ("second_check_condition", ("", "CLOSED TIGHT", 'SYN003')),
            ("relief_valve_reading", ("0", "-0.5", "1.6", "DNO", "NaN")),
            ("relief_valve_condition", ("OPENED", "DID NOT OPEN", 'SYN003')),
            ("test_result", ("PASS", "UATT")),
            ("repairs_made", ("", "REPAIRED")),
            ("remarks", ("FAIL", "FAILED", "NONE", "N/A", "NA", "UNKNOWN", "123", "TWU CONF #123")),
        ):
            changes.extend({field: value} for value in values)
        for field in (
            "air_inlet_reading", "air_inlet_condition", "check_valve_reading", "check_valve_condition",
            "after_repair_date", "after_repair_time", "after_repair_first_check", "after_repair_second_check",
            "after_repair_relief_valve", "after_repair_air_inlet", "after_repair_check_valve",
        ):
            changes.append({field: "0"})
        for change in changes:
            with self.subTest(change=change):
                source = base_source()
                source.assemblies = [dcva_combined(**change)]
                with self.assertRaises(TwuAdapterError):
                    adapt_twu(source)


    def test_uatt_aliases_both_assemblies_and_verbatim_reasons(self):
        for kind in ("RPBA", "DCVA"):
            for alias in ("UATT", "UTT", "UNABLE TO TEST"):
                for reason in ("Assembly winterized", "Water shut off", "Assembly inaccessible",
                               "Site conditions prevented testing", "Assembly damaged and could not be tested",
                               "  Locked gate prevented access to test cocks  "):
                    with self.subTest(kind=kind, alias=alias, reason=reason):
                        source = base_source()
                        source.assemblies = [uatt_assembly(kind, test_result=alias, remarks=reason)]
                        before = vars(source.assemblies[0]).copy()
                        report = adapt_twu(source)[0]
                        self.assertEqual(report.outcome, "UATT")
                        self.assertIsNone(report.passed)
                        self.assertEqual(validate_twu_performance(report), "UATT")
                        self.assertEqual(report.remarks, reason)
                        self.assertEqual(report.customer_name, source.customer_name)
                        self.assertEqual(report.manufacturer, source.assemblies[0].manufacturer)
                        self.assertEqual(report.gauge_serial, source.gauge_serial_number)
                        self.assertEqual(report.tester_name, source.licensed_tester)
                        self.assertEqual(report.initial_time, source.assemblies[0].initial_time)
                        self.assertEqual(vars(source.assemblies[0]), before)

    def test_uatt_hard_gate_rejects_invalid_source_content(self):
        changes = []
        for field, values in (
            ("remarks", ("", "   ", "UATT", "UTT", "UNABLE TO TEST", "NONE", "N/A", "NA",
                         "UNKNOWN", "123", "FAIL", "PASS", "PASSED", "UATT - UTT",
                         "TWU CONF #123", "Unable to test: UNKNOWN")),
            ("test_result", ("", "PASS", "FAIL", "PASS UATT", "FAIL/UATT", 'SYN003')),
            ("repairs_made", ("", "REPAIRED", "REPLACED CV1")),
            ("assembly_type", ("PVB", "SVB", "RPBA-D", "DCVA-D")),
        ):
            changes.extend({field: value} for value in values)
        for field in (
            "first_check_reading", "first_check_condition", "second_check_reading", "second_check_condition",
            "relief_valve_reading", "relief_valve_condition", "air_inlet_reading", "air_inlet_condition",
            "check_valve_reading", "check_valve_condition", "after_repair_date", "after_repair_time",
            "after_repair_first_check", "after_repair_second_check", "after_repair_relief_valve",
            "after_repair_air_inlet", "after_repair_check_valve",
        ):
            changes.append({field: "0"})
        for kind in ("RPBA", "DCVA"):
            for change in changes:
                with self.subTest(kind=kind, change=change):
                    source = base_source()
                    source.assemblies = [uatt_assembly(kind, **change)]
                    before = vars(source.assemblies[0]).copy()
                    with self.assertRaises(TwuAdapterError):
                        adapt_twu(source)
                    self.assertEqual(vars(source.assemblies[0]), before)

    def test_measured_zero_and_existing_outcomes_are_not_uatt(self):
        for assembly, outcome in (
            (rpba(), "PASS"),
            (dcva(test_result="FAIL", first_check_reading="0", first_check_condition="LEAKED",
                  remarks="CV1 leaked"), "FAIL"),
            (numeric_rv_fail(relief_valve_reading="0"), "FAIL"),
        ):
            source = base_source()
            source.assemblies = [assembly]
            report = adapt_twu(source)[0]
            self.assertEqual(report.outcome, outcome)
            self.assertIs(report.passed, outcome == "PASS")
            self.assertNotEqual(validate_twu_performance(report), "UATT")


    def test_numeric_rv_fail_admission_and_source_integrity(self):
        for first, second, rv, effective in (
            ("8.0", "1.6", "1.6", "1.6"), ("8.0", "1.6", "1.9", "1.9"),
            ("8.0", "1.6", "-0.5", "0"), ("5.0", "1.0", "1.9", "1.9"),
            ("5.0", "1.0", "-0.0", "0"),
        ):
            for remark in ("", "RV opened below minimum", "  RV opened at 1.6 psi  "):
                with self.subTest(first=first, second=second, rv=rv, remark=remark):
                    source = base_source()
                    source.assemblies = [numeric_rv_fail(
                        first_check_reading=first, second_check_reading=second,
                        relief_valve_reading=rv, remarks=remark,
                    )]
                    before = vars(source.assemblies[0]).copy()
                    report = adapt_twu(source)[0]
                    self.assertEqual(validate_twu_performance(report), "RPBA_NUMERIC_RV_FAIL")
                    self.assertEqual(report.first_check, first)
                    self.assertEqual(report.second_check, second)
                    self.assertEqual(report.relief_valve, effective)
                    self.assertEqual(report.remarks, remark)
                    self.assertFalse(report.passed)
                    self.assertEqual(vars(source.assemblies[0]), before)

    def test_numeric_rv_fail_rejects_unapproved_source_variants(self):
        changes = [{"test_result": "PASS"}]
        for field, values in (
            ("first_check_reading", ("4.9", "4.6", "", "abc", "NaN", "sNaN", "Infinity", "-Infinity")),
            ("second_check_reading", ("0.9", "-0.5", "", "abc", "NaN", "Infinity")),
            ("relief_valve_reading", ("2.0", "2.1", "", "abc", "NaN", "sNaN", "Infinity", "-Infinity", "DNO")),
            ("first_check_condition", ("", "LEAKED", 'SYN003')),
            ("second_check_condition", ("", "LEAKED", 'SYN003')),
            ("relief_valve_condition", ("", "DID NOT OPEN", 'SYN003')),
            ("repairs_made", ("", "REPAIRED")),
            ("remarks", ("FAIL", "FAILED", "NONE", "N/A", "NA", "UNKNOWN", "123", "TWU CONF #123")),
        ):
            changes.extend({field: value} for value in values)
        for field in (
            "air_inlet_reading", "air_inlet_condition", "check_valve_reading",
            "check_valve_condition", "after_repair_date", "after_repair_time",
            "after_repair_first_check", "after_repair_second_check",
            "after_repair_relief_valve", "after_repair_air_inlet", "after_repair_check_valve",
        ):
            changes.append({field: "UNAPPROVED"})
        for change in changes:
            with self.subTest(change=change):
                source = base_source()
                source.assemblies = [numeric_rv_fail(**change)]
                before = vars(source.assemblies[0]).copy()
                with self.assertRaises(TwuAdapterError):
                    adapt_twu(source)
                self.assertEqual(vars(source.assemblies[0]), before)


    def test_dcva_cv1_fail_admission_and_source_preservation(self):
        for first, second, effective in (
            ("0.6", "1.6", "0.6"), ("0.9", "1.6", "0.9"),
            ("-0.5", "1.6", "0"), ("0", "1.0", "0"),
        ):
            for remark in ("", "First check leaked at 0.6 psi", "  CV1 leaked  "):
                with self.subTest(first=first, second=second, remark=remark):
                    source = base_source()
                    source.assemblies = [dcva(
                        test_result="FAIL", first_check_reading=first,
                        first_check_condition="LEAKED", second_check_reading=second,
                        remarks=remark,
                    )]
                    before = vars(source.assemblies[0]).copy()
                    report = adapt_twu(source)[0]
                    self.assertEqual(validate_twu_performance(report), "DCVA_CV1_FAIL")
                    self.assertEqual(report.first_check, effective)
                    self.assertEqual(report.second_check, second)
                    self.assertEqual(report.remarks, remark)
                    self.assertEqual(vars(source.assemblies[0]), before)

    def test_dcva_cv1_fail_rejects_unapproved_source_states(self):
        changes = [{"test_result": "PASS"}]
        for field, values in (
            ("first_check_reading", ("1.0", "2.0", "", "abc", "NaN", "sNaN", "Infinity", "-Infinity")),
            ("second_check_reading", ("0.9", "-0.5", "", "abc", "NaN", "sNaN", "Infinity", "-Infinity")),
            ("first_check_condition", ("", "CLOSED TIGHT", 'SYN003')),
            ("second_check_condition", ("", "LEAKED", 'SYN003')),
            ("relief_valve_reading", ("0", "-0.5", "2.4", "DNO", 'SYN003', "NaN")),
            ("relief_valve_condition", ("OPENED", "DID NOT OPEN", 'SYN003')),
            ("repairs_made", ("", "REPAIRED")),
            ("remarks", ("FAIL", "FAILED", "NONE", "N/A", "UNKNOWN", "123", "TWU CONF #123")),
        ):
            changes.extend({field: value} for value in values)
        for field in (
            "air_inlet_reading", "air_inlet_condition", "check_valve_reading",
            "check_valve_condition", "after_repair_date", "after_repair_time",
            "after_repair_first_check", "after_repair_second_check",
            "after_repair_relief_valve", "after_repair_air_inlet", "after_repair_check_valve",
        ):
            changes.append({field: "UNAPPROVED"})
        for change in changes:
            with self.subTest(change=change):
                values = dict(test_result="FAIL", first_check_reading="0.6",
                              first_check_condition="LEAKED", second_check_reading="1.6")
                values.update(change)
                source = base_source()
                source.assemblies = [dcva(**values)]
                with self.assertRaises(TwuAdapterError):
                    adapt_twu(source)


    def test_cv1_termination_admission_and_effective_boundaries(self):
        for first, second, effective in (
            ("3.2", "1.6", "3.2"), ("4.9", "1.6", "4.9"),
            ("-0.5", "1.6", "0"), ("0", "1.0", "0"),
        ):
            with self.subTest(first=first, second=second):
                source = base_source()
                source.assemblies = [cv1_termination(
                    first_check_reading=first, second_check_reading=second,
                )]
                before = vars(source.assemblies[0]).copy()
                report = adapt_twu(source)[0]
                self.assertEqual(report.first_check, effective)
                self.assertEqual(report.second_check, second)
                self.assertEqual(report.relief_valve, "")
                self.assertEqual(report.first_check_condition, "LEAKED")
                self.assertEqual(report.second_check_condition, "CLOSED TIGHT")
                self.assertEqual(report.remarks, "CV1 BELOW 5 PSI MINIMUM")
                self.assertEqual(report.repairs_main, "NONE")
                self.assertFalse(report.passed)
                self.assertEqual(vars(source.assemblies[0]), before)

    def test_cv1_termination_rejects_every_unapproved_source_variant(self):
        changes = [
            {"first_check_reading": "5.0"},
            {"test_result": "PASS"},
        ]
        for field, values in (
            ("relief_valve_reading", ("0", "-0.5", "2.4", "DNO", 'SYN003')),
            ("relief_valve_condition", ("OPENED", "DID NOT OPEN")),
            ("second_check_reading", ("0.9", "-0.5")),
            ("first_check_condition", ("", "CLOSED TIGHT", 'SYN003')),
            ("second_check_condition", ("", "LEAKED", 'SYN003')),
            ("remarks", ("FAIL", "FAILED", "NONE", "N/A", "NA", "UNKNOWN")),
            ("repairs_made", ("", "REPAIRED")),
        ):
            changes.extend({field: value} for value in values)
        for field in (
            "air_inlet_reading", "air_inlet_condition", "check_valve_reading",
            "check_valve_condition", "after_repair_date", "after_repair_time",
            "after_repair_first_check", "after_repair_second_check",
            "after_repair_relief_valve", "after_repair_air_inlet",
            "after_repair_check_valve",
        ):
            changes.append({field: "UNAPPROVED"})
        for field in ("first_check_reading", "second_check_reading"):
            changes.extend({field: value} for value in (
                "", "abc", "NaN", "sNaN", "Infinity", "-Infinity",
            ))
        for change in changes:
            with self.subTest(change=change):
                source = base_source()
                source.assemblies = [cv1_termination(**change)]
                before = vars(source.assemblies[0]).copy()
                with self.assertRaises(TwuAdapterError):
                    adapt_twu(source)
                self.assertEqual(vars(source.assemblies[0]), before)

    def test_blank_rpba_relief_remains_invalid_outside_cv1_termination(self):
        for changes in (
            {},
            dict(test_result="FAIL", second_check_reading="0.6",
                 second_check_condition="LEAKED", remarks="CV2 leaked"),
        ):
            with self.subTest(changes=changes):
                source = base_source()
                source.assemblies = [rpba(relief_valve_reading="",
                                          relief_valve_condition="", **changes)]
                with self.assertRaises(TwuAdapterError):
                    adapt_twu(source)


    def test_adapts_dcva(self):
        source = base_source()
        source.assemblies = [dcva()]

        reports = adapt_twu(source)

        self.assertEqual(len(reports), 1)

        report = reports[0]

        self.assertEqual(report.assembly_type, "DCVA")
        self.assertEqual(report.model, "C300")
        self.assertEqual(report.first_check, "2.8")
        self.assertEqual(report.second_check, "3.8")
        self.assertIsNone(report.relief_valve)
        self.assertTrue(report.passed)
        self.assertTrue(report.code_compliant)
        self.assertFalse(report.auxiliary_supply)

    def test_adapts_rpba(self):
        source = base_source()
        source.assemblies = [rpba()]

        report = adapt_twu(source)[0]

        self.assertEqual(report.assembly_type, "RPBA")
        self.assertEqual(report.relief_valve, "2.4")
        self.assertEqual(report.remarks, "NORTH RISER")

    def test_one_report_per_assembly(self):
        source = base_source()
        source.assemblies = [
            rpba(assembly_number=1),
            dcva(assembly_number=2),
        ]

        reports = adapt_twu(source)

        self.assertEqual(len(reports), 2)
        self.assertEqual(reports[0].assembly_type, "RPBA")
        self.assertEqual(reports[1].assembly_type, "DCVA")

    def test_combines_two_line_addresses(self):
        source = base_source()
        source.assemblies = [dcva()]

        report = adapt_twu(source)[0]

        self.assertEqual(
            report.service_address,
            '112 Example St, Example City 06, AR 00000',
        )
        self.assertEqual(
            report.company_address,
            '113 Example St\nExample City 01, AR 00000',
        )

    def test_assembly_date_falls_back_to_common_test_date(self):
        source = base_source()
        source.assemblies = [
            dcva(initial_date="")
        ]

        report = adapt_twu(source)[0]

        self.assertEqual(
            report.initial_date,
            "08/29/2026",
        )

    def test_dcva_cv2_fail_preserves_supplied_reading_and_remark(self):
        source = base_source()
        source.assemblies = [
            dcva(
                test_result="FAIL",
                first_check_reading="3.0",
                second_check_reading="0",
                second_check_condition="LEAKED",
                remarks="NO PRESSURE READING CV2",
            )
        ]

        report = adapt_twu(source)[0]

        self.assertFalse(report.passed)
        self.assertEqual(report.second_check, "0")
        self.assertEqual(report.second_check_condition, "LEAKED")
        self.assertEqual(report.remarks, "NO PRESSURE READING CV2")

    def test_rpba_cv2_fail_preserves_supplied_remark(self):
        source = base_source()
        source.assemblies = [rpba(
            test_result="FAIL",
            first_check_reading="9.0",
            relief_valve_reading="3.0",
            second_check_reading="0.6",
            second_check_condition="LEAKED",
            remarks="CV2 failed to hold required pressure",
        )]

        report = adapt_twu(source)[0]
        self.assertFalse(report.passed)
        self.assertEqual(report.second_check, "0.6")
        self.assertEqual(report.remarks, "CV2 failed to hold required pressure")

    def test_negative_dcva_cv2_is_zero_floored_without_changing_source(self):
        source = base_source()
        source.assemblies = [dcva(
            test_result="FAIL", second_check_reading="-0.1",
            second_check_condition="LEAKED", remarks="CV2 leaked",
        )]

        report = adapt_twu(source)[0]
        self.assertFalse(report.passed)
        self.assertEqual(report.second_check, "0")
        self.assertEqual(source.assemblies[0].second_check_reading, "-0.1")

    def test_negative_rpba_cv2_is_zero_floored_without_changing_source(self):
        source = base_source()
        source.assemblies = [rpba(
            test_result="FAIL", second_check_reading="-3.0",
            second_check_condition="LEAKED", remarks="CV2 leaked",
        )]

        report = adapt_twu(source)[0]
        self.assertFalse(report.passed)
        self.assertEqual(report.second_check, "0")
        self.assertEqual(source.assemblies[0].second_check_reading, "-3.0")

    def test_explicit_dno_adapts_both_cv2_results_without_changing_source(self):
        for second, condition, relief_condition, remark in (
            ("1.6", "CLOSED TIGHT", "", "Relief Valve did not open"),
            ("0.6", "LEAKED", "DID NOT OPEN", "CV2 below 1 psi"),
            ("0.6", "LEAKED", "", "Relief Valve did not open; CV2 below 1 psi"),
        ):
            with self.subTest(second=second, relief_condition=relief_condition):
                source = base_source()
                source.assemblies = [rpba(
                    test_result="FAIL", first_check_reading="8.0",
                    relief_valve_reading="DNO",
                    relief_valve_condition=relief_condition,
                    second_check_reading=second,
                    second_check_condition=condition,
                    remarks=remark,
                )]
                report = adapt_twu(source)[0]
                self.assertEqual(source.assemblies[0].relief_valve_reading, "DNO")
                self.assertEqual(report.relief_valve, "DNO")
                self.assertEqual(report.second_check, second)
                self.assertFalse(report.passed)
                self.assertEqual(report.remarks, remark)

    def test_dno_conflicts_and_cv1_failure_stop(self):
        cases = (
            rpba(test_result="FAIL", relief_valve_reading="DNO",
                 relief_valve_condition="OPENED", remarks="RV did not open"),
            rpba(test_result="FAIL", first_check_reading="4.9",
                 relief_valve_reading="DNO", relief_valve_condition="",
                 remarks="CV1 failed"),
            rpba(test_result="FAIL", relief_valve_reading="DNO",
                 relief_valve_condition="", remarks=""),
            rpba(test_result="PASS", relief_valve_reading="DNO",
                 relief_valve_condition=""),
            rpba(test_result="FAIL", relief_valve_reading="DNO",
                 relief_valve_condition="", second_check_reading="0.6",
                 second_check_condition="CLOSED TIGHT", remarks="RV did not open"),
            rpba(test_result="FAIL", relief_valve_reading="DNO",
                 relief_valve_condition="", remarks="RV did not open",
                 repairs_made="REPAIRED"),
            rpba(test_result="FAIL", relief_valve_reading="DNO",
                 relief_valve_condition="", remarks="RV did not open",
                 after_repair_relief_valve="2.5"),
        )
        for assembly in cases:
            with self.subTest(assembly=assembly):
                source = base_source()
                source.assemblies = [assembly]
                with self.assertRaises(TwuAdapterError):
                    adapt_twu(source)

        source = base_source()
        source.assemblies = [rpba(
            test_result="FAIL", first_check_reading="4.9",
            relief_valve_reading="DNO", relief_valve_condition="OPENED",
            remarks="CV1 failed",
        )]
        with self.assertRaisesRegex(TwuAdapterError, "CV1 FAIL"):
            adapt_twu(source)

    def test_dno_is_distinct_from_blank_and_numeric_relief(self):
        self.assertEqual(normalize_twu_reading("-0.5", "Relief Valve"), "0")
        self.assertEqual(normalize_twu_reading("0", "Relief Valve"), "0")
        self.assertEqual(normalize_twu_reading("1.4", "Relief Valve"), "1.4")
        for relief in ("", "0", "-0.5", "1.4", 'SYN003'):
            with self.subTest(relief=relief):
                source = base_source()
                source.assemblies = [rpba(
                    test_result="FAIL", relief_valve_reading=relief,
                    relief_valve_condition="DID NOT OPEN",
                    remarks="Relief valve did not open",
                )]
                with self.assertRaises(TwuAdapterError):
                    adapt_twu(source)
                self.assertEqual(source.assemblies[0].relief_valve_reading, relief)

        for relief in ("0", "-0.5", "1.4"):
            source = base_source()
            source.assemblies = [rpba(
                test_result="FAIL", relief_valve_reading=relief,
                relief_valve_condition="OPENED", remarks="RV below minimum",
            )]
            with self.subTest(numeric_relief=relief):
                report = adapt_twu(source)[0]
                self.assertEqual(validate_twu_performance(report), "RPBA_NUMERIC_RV_FAIL")
                self.assertEqual(report.relief_valve, normalize_twu_reading(relief, "Relief Valve"))
                self.assertEqual(source.assemblies[0].relief_valve_reading, relief)

    def test_pass_threshold_boundaries(self):
        for assembly in (
            dcva(first_check_reading="1.0", second_check_reading="1.0"),
            rpba(first_check_reading="5.0", relief_valve_reading="2.0",
                 second_check_reading="1.0"),
        ):
            with self.subTest(assembly=assembly.assembly_type):
                source = base_source()
                source.assemblies = [assembly]
                self.assertTrue(adapt_twu(source)[0].passed)

    def test_pass_rejects_invalid_and_failing_readings(self):
        cases = [
            dcva(first_check_reading="0.9"),
            dcva(second_check_reading="0"),
            dcva(second_check_reading="NaN"),
            dcva(second_check_reading="sNaN"),
            dcva(second_check_reading="Infinity"),
            dcva(second_check_reading="-Infinity"),
            dcva(second_check_reading="abc"),
            dcva(second_check_reading=""),
            rpba(first_check_reading="4.9"),
            rpba(relief_valve_reading="1.9"),
            rpba(first_check_reading="5.0", relief_valve_reading="2.1"),
            rpba(relief_valve_reading="NaN"),
            rpba(relief_valve_reading="sNaN"),
        ]
        for assembly in cases:
            with self.subTest(assembly=assembly):
                source = base_source()
                source.assemblies = [assembly]
                with self.assertRaises(TwuAdapterError):
                    adapt_twu(source)

    def test_every_required_reading_rejects_invalid_numeric_values(self):
        for value in ("NaN", "sNaN", "Infinity", "-Infinity", "", "abc"):
            for field in ("first_check_reading", "second_check_reading"):
                with self.subTest(field=field, value=value):
                    source = base_source()
                    source.assemblies = [dcva(**{field: value})]
                    with self.assertRaises(TwuAdapterError):
                        adapt_twu(source)
            with self.subTest(field="relief_valve_reading", value=value):
                source = base_source()
                source.assemblies = [rpba(relief_valve_reading=value)]
                with self.assertRaises(TwuAdapterError):
                    adapt_twu(source)

    def test_unsupported_fail_patterns_stop(self):
        cases = [
            dcva(test_result="FAIL", first_check_reading="0.5",
                 second_check_reading="0", second_check_condition="LEAKED",
                 remarks="CV1 and CV2 failed"),
            dcva(test_result="FAIL", first_check_condition="LEAKED",
                 second_check_reading="0", second_check_condition="LEAKED",
                 remarks="CV1 leaked"),
            dcva(test_result="FAIL", second_check_reading="1.0",
                 second_check_condition="LEAKED", remarks="CV2 leaked"),
            rpba(test_result="FAIL", relief_valve_reading="DNO",
                 second_check_reading="0.6", second_check_condition="LEAKED",
                 remarks="RV did not open"),
            rpba(test_result="FAIL", first_check_reading="4.9", relief_valve_reading="1.9",
                 second_check_reading="0.6", second_check_condition="LEAKED",
                 remarks="CV1, RV and CV2 failed"),
            rpba(test_result="FAIL", relief_valve_condition="DID NOT OPEN",
                 second_check_reading="0.6", second_check_condition="LEAKED",
                 remarks="RV did not open"),
            dcva(test_result="FAIL", second_check_reading="0",
                 second_check_condition="LEAKED", remarks=""),
            dcva(test_result="FAIL", second_check_reading="0",
                 second_check_condition="LEAKED", remarks="NONE"),
            dcva(test_result="FAIL", second_check_reading="0",
                 second_check_condition="LEAKED", remarks="CV2 leaked",
                 after_repair_second_check="1.5"),
            dcva(test_result="FAIL", second_check_reading="0",
                 second_check_condition="LEAKED", remarks="CV2 leaked",
                 repairs_made="REPLACED CV2"),
        ]
        for assembly in cases:
            with self.subTest(assembly=assembly):
                source = base_source()
                source.assemblies = [assembly]
                with self.assertRaises(TwuAdapterError):
                    adapt_twu(source)

    def test_unsupported_assembly_stops(self):
        source = base_source()
        source.assemblies = [
            dcva(
                assembly_type="DCVA-D"
            )
        ]

        with self.assertRaises(TwuAdapterError):
            adapt_twu(source)

    def test_pass_condition_contradiction_stops(self):
        source = base_source()
        source.assemblies = [
            dcva(
                first_check_condition="LEAKED"
            )
        ]

        with self.assertRaises(TwuAdapterError):
            adapt_twu(source)

    def test_rpba_pass_requires_opened_relief_condition(self):
        source = base_source()
        source.assemblies = [
            rpba(
                relief_valve_condition="DID NOT OPEN"
            )
        ]

        with self.assertRaises(TwuAdapterError):
            adapt_twu(source)

    def test_yes_no_fields_must_be_explicit(self):
        source = base_source()
        source.assemblies = [
            dcva(
                code_compliant=""
            )
        ]

        with self.assertRaises(TwuAdapterError):
            adapt_twu(source)


if __name__ == "__main__":
    unittest.main()
