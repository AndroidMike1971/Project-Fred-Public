# All populated identities and identifiers in these fixtures are synthetic.
import tempfile
import unittest
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch

from pypdf import PdfReader
from reportlab.pdfgen import canvas

import project_fred.caw_pdf as caw_pdf
from project_fred.batch_validation import validate_batch
from project_fred.caw_adapter import (
    CawAdapterError,
    CawReportOptions,
    CawTechnicianConfig,
    build_caw_report_data,
)
from project_fred.caw_pdf import (
    C,
    R,
    CawPdfError,
    CawReportData,
    render_caw_report,
)
from project_fred.models import Assembly, Location
from project_fred.production_execution import (
    ProductionExecutionError,
    execute_caw_production,
    execute_production,
)
from project_fred.production_plan import build_production_plan
from project_fred.validation import (
    CAW_RPZA_CV1_FAIL_REMARK,
    RPZA_BRANCH_NOT_APPLICABLE,
    RPZA_BRANCH_REASON_CV1_FAILED,
    validate_assembly,
    validate_assembly_for_form,
)


CONFIG = CawTechnicianConfig(
    tester_name='Test Tech 01',
    att_number='T01',
    company_name='Example Co 01',
    tester_phone='202-555-0101',
    gauge_serial='G00001',
    gauge_calibration_date="02/17/2026",
)


def make_assembly(**changes):
    values = dict(
        service_type="D",
        assembly_type="R",
        make="AMES",
        model="C300",
        size='4"',
        serial_number='SYN002',
        location="RISER ROOM",
        height='24"',
        freeze_protection="IB",
        cv1="4.8",
        rv="",
        cv2="1.2",
        remarks="CONF# 2409999",
    )
    values.update(changes)
    return Assembly(**values)


def make_location(*, form="C", assembly=None):
    if assembly is None:
        assembly = make_assembly()

    return Location(
        customer='Example Site 02',
        address='101 Example St\nExample City 01, AR 00000',
        business_type="COMMERCIAL",
        form=form,
        date="09/15/2026",
        time="1400",
        assemblies=[assembly],
    )


def make_blank(path):
    c = canvas.Canvas(str(path), pagesize=(612, 792))
    c.showPage()
    c.save()


class CawCv1FailureTests(unittest.TestCase):
    def test_negative_cv1_uses_existing_termination_and_renders_zero(self):
        assembly = make_assembly(cv1="-0.5")
        location = make_location(assembly=assembly)
        plan = build_production_plan([location])
        self.assertEqual(plan.items[0].rpza_branch_reason, "CV1_FAILED")
        self.assertIsNone(plan.items[0].buffer)
        self.assertEqual(assembly.cv1, "-0.5")

        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        blank = root / "blank.pdf"
        make_blank(blank)
        with patch("project_fred.caw_pdf._draw_text_box",
                   wraps=caw_pdf._draw_text_box) as draw_text:
            results = execute_caw_production([location], blank, root / "output", CONFIG)

        values = [call.args[2] for call in draw_text.call_args_list
                  if call.args[1] == R["rpza_cv1"]]
        self.assertEqual(values, ["0"])
        text = PdfReader(results[0].output_path).pages[0].extract_text()
        self.assertNotIn("-0.5", text)
        self.assertIn(CAW_RPZA_CV1_FAIL_REMARK, text)
        self.assertEqual(assembly.cv1, "-0.5")

    def test_global_rpza_rule_remains_unchanged(self):
        validation = validate_assembly(make_assembly())

        self.assertFalse(validation.ready)
        self.assertIn("RV reading is missing.", validation.blockers)

    def test_caw_validation_preserves_intentional_branch_state(self):
        validation = validate_assembly_for_form(make_assembly(), "C")

        self.assertTrue(validation.ready)
        self.assertEqual(validation.result, "FAIL")
        self.assertIsNone(validation.buffer)
        self.assertEqual(
            validation.rpza_branch_state,
            RPZA_BRANCH_NOT_APPLICABLE,
        )
        self.assertEqual(
            validation.rpza_branch_reason,
            RPZA_BRANCH_REASON_CV1_FAILED,
        )

    def test_caw_cv1_failure_does_not_require_cv2(self):
        validation = validate_assembly_for_form(
            make_assembly(cv2=""),
            "C",
        )

        self.assertTrue(validation.ready)
        self.assertEqual(validation.result, "FAIL")

    def test_scope_does_not_generalize_to_generic(self):
        validation = validate_assembly_for_form(make_assembly(), "G")

        self.assertFalse(validation.ready)
        self.assertIn("RV reading is missing.", validation.blockers)

    def test_batch_and_plan_preserve_caw_branch_state(self):
        location = make_location()

        batch = validate_batch([location])
        self.assertTrue(batch.ready)

        plan = build_production_plan([location])
        item = plan.items[0]

        self.assertEqual(item.result, "FAIL")
        self.assertEqual(item.route_code, "C")
        self.assertEqual(
            item.rpza_branch_state,
            RPZA_BRANCH_NOT_APPLICABLE,
        )
        self.assertEqual(
            item.rpza_branch_reason,
            RPZA_BRANCH_REASON_CV1_FAILED,
        )

    def test_adapter_uses_blank_rv_and_exact_remark(self):
        location = make_location()
        item = build_production_plan([location]).items[0]

        data = build_caw_report_data(
            location,
            location.assemblies[0],
            CONFIG,
            result=item.result,
            rpza_branch_state=item.rpza_branch_state,
            rpza_branch_reason=item.rpza_branch_reason,
        )

        self.assertEqual(data.cv1, "4.8")
        self.assertIsNone(data.rv)
        self.assertEqual(data.cv2, "1.2")
        self.assertFalse(data.passed)
        self.assertEqual(data.remarks, CAW_RPZA_CV1_FAIL_REMARK)
        self.assertEqual(data.confirmation_number, "2409999")

    def test_renderer_uses_only_approved_pass_boxes(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        blank = root / "blank.pdf"
        output = root / "report.pdf"
        make_blank(blank)

        data = CawReportData(
            date_of_test="09/15/2026",
            test_time="1400",
            customer_name='Example Site 02',
            service_address='101 Example St, Example City 01, AR 00000',
            business_type="COMMERCIAL",
            service_type="D",
            assembly_type="R",
            size='4"',
            manufacturer="AMES",
            model="C300",
            serial_number='SYN002',
            assembly_location="RISER ROOM",
            height='24"',
            freeze_protection="IB",
            cv1="4.8",
            rv=None,
            cv2="1.2",
            tester_name='Test Tech 01',
            att_number='T01',
            company_name='Example Co 01',
            tester_phone='202-555-0101',
            gauge_serial='G00001',
            gauge_calibration_date="02/17/2026",
            remarks=CAW_RPZA_CV1_FAIL_REMARK,
            passed=False,
            rpza_branch_state=RPZA_BRANCH_NOT_APPLICABLE,
            rpza_branch_reason=RPZA_BRANCH_REASON_CV1_FAILED,
        )

        with patch("project_fred.caw_pdf._draw_check") as draw_check:
            render_caw_report(blank, output, data)

        checked = [call.args[1] for call in draw_check.call_args_list]

        self.assertNotIn(C["rpza_pass_1"], checked)
        self.assertNotIn(C["rpza_pass_2"], checked)
        self.assertNotIn(C["rpza_pass_3"], checked)
        self.assertIn(C["rpza_pass_4"], checked)
        self.assertIn(C["rpza_pass_5"], checked)
        self.assertIn(C["rpza_pass_6"], checked)
        self.assertIn(C["overall_fail"], checked)
        self.assertNotIn(C["overall_pass"], checked)

    def test_dedicated_caw_executor_generates_cv1_failure(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        blank = root / "blank.pdf"
        output = root / "output"
        make_blank(blank)

        results = execute_caw_production(
            locations=[make_location()],
            blank_path=blank,
            output_dir=output,
            config=CONFIG,
        )

        self.assertEqual(len(results), 1)
        text = PdfReader(results[0].output_path).pages[0].extract_text()
        self.assertIn("4.8", text)
        self.assertIn("1.2", text)
        self.assertIn(CAW_RPZA_CV1_FAIL_REMARK, text)

    def test_mixed_executor_generates_cv1_failure(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        blank = root / "blank.pdf"
        output = root / "output"
        make_blank(blank)

        results = execute_production(
            locations=[make_location()],
            output_dir=output,
            caw_blank_path=blank,
            caw_config=CONFIG,
        )

        self.assertEqual(len(results), 1)
        self.assertTrue(results[0].output_path.exists())


class CawDcvaCv1FailureTests(unittest.TestCase):
    REMARK = "CV1 FAILED TO HOLD MINIMUM PRESSURE"

    def assembly(self, **changes):
        values = dict(
            assembly_type="D", cv1="0.8", cv2="1.4", rv="",
            remarks=f"CONF# 2409999 {self.REMARK}",
        )
        values.update(changes)
        return make_assembly(**values)

    def adapt(self, assembly=None, **kwargs):
        if assembly is None:
            assembly = self.assembly()
        return build_caw_report_data(
            make_location(assembly=assembly), assembly, CONFIG,
            result="FAIL", **kwargs,
        )

    def workspace(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        blank = root / "blank.pdf"
        make_blank(blank)
        return blank, root / "output"

    def execute(self, mixed, locations, blank, output):
        if mixed:
            return execute_production(
                locations, output, caw_blank_path=blank, caw_config=CONFIG,
            )
        return execute_caw_production(locations, blank, output, CONFIG)

    def test_adapter_preserves_readings_remark_and_confirmation(self):
        assembly = self.assembly()
        data = self.adapt(assembly)
        self.assertEqual((data.cv1, data.cv2, data.rv), ("0.8", "1.4", None))
        self.assertFalse(data.passed)
        self.assertEqual(data.remarks, self.REMARK)
        self.assertEqual(data.confirmation_number, "2409999")
        self.assertEqual(assembly.remarks, f"CONF# 2409999 {self.REMARK}")
        self.assertIsNone(data.rpza_branch_state)
        self.assertIsNone(data.rpza_branch_reason)

        data = self.adapt(options=CawReportOptions(confirmation_number='CF0002'))
        self.assertEqual(data.confirmation_number, 'CF0002')
        self.assertEqual(data.remarks, self.REMARK)

    def test_cv2_minimum_boundary_is_supported(self):
        data = self.adapt(self.assembly(cv1="0.999", cv2="1.0"))
        blank, output = self.workspace()
        render_caw_report(blank, output, data)
        self.assertTrue(output.exists())

    def test_renderer_matches_approved_checkbox_pattern_and_flattening(self):
        blank, output = self.workspace()
        data = self.adapt()
        from project_fred.caw_pdf import _draw_check

        with patch("project_fred.caw_pdf._draw_check", wraps=_draw_check) as draw:
            render_caw_report(blank, output, data)

        checked = [call.args[1] for call in draw.call_args_list]
        for name in ("dcva", "dcva_pass_2", "dcva_pass_3", "dcva_pass_4",
                     "overall_fail", "air_gap_no", "strainer_no"):
            self.assertIn(C[name], checked)
        for name in ("dcva_pass_1", "overall_pass", "rpza",
                     "rpza_pass_1", "rpza_pass_2", "rpza_pass_3",
                     "rpza_pass_4", "rpza_pass_5", "rpza_pass_6"):
            self.assertNotIn(C[name], checked)

        reader = PdfReader(output)
        self.assertEqual(len(reader.pages), 1)
        self.assertFalse(reader.pages[0].get("/Annots"))
        self.assertNotIn("/AcroForm", reader.trailer["/Root"])
        text = reader.pages[0].extract_text()
        for value in ("0.8", "1.4", self.REMARK, "2409999"):
            self.assertIn(value, text)

    def test_adapter_and_renderer_reject_other_hydraulic_cases(self):
        cases = [
            dict(cv1="1.0"),
            dict(cv2="0.8"), dict(rv="2.0"),
        ]
        for field in ("cv1", "cv2"):
            for value in ("", "invalid", "NaN", "sNaN", "Infinity", "-Infinity"):
                cases.append({field: value})
        for changes in cases:
            with self.subTest(changes=changes):
                with self.assertRaises(CawAdapterError):
                    self.adapt(self.assembly(**changes))
                data = self.adapt()
                for name, value in changes.items():
                    setattr(data, name, value)
                # Validation must reject before opening a blank or writing output.
                with self.assertRaises(CawPdfError):
                    render_caw_report("unused-blank.pdf", "unused-output.pdf", data)

    def test_missing_failure_remark_is_blocked(self):
        for remark in ("", "   ", "CONF# 2409999", "CAW CONFIRMATION #2409999"):
            with self.subTest(remark=remark):
                with self.assertRaises(CawAdapterError):
                    self.adapt(self.assembly(remarks=remark))
        data = self.adapt()
        data.remarks = ""
        with self.assertRaises(CawPdfError):
            render_caw_report("unused-blank.pdf", "unused-output.pdf", data)

    def test_dedicated_and_mixed_executors_generate_dcva_failure(self):
        for mixed in (False, True):
            with self.subTest(mixed=mixed):
                blank, output = self.workspace()
                locations = [make_location(assembly=self.assembly())]
                plan = build_production_plan(locations)
                self.assertEqual(plan.items[0].result, "FAIL")
                results = self.execute(mixed, locations, blank, output)
                self.assertEqual(len(results), 1)
                self.assertEqual(results[0].filename, plan.items[0].filename)
                text = PdfReader(results[0].output_path).pages[0].extract_text()
                self.assertIn(self.REMARK, text)

    def test_unsupported_report_prevents_entire_batch_release(self):
        cases = [
            dict(cv2="0.8"),
            dict(cv1="NaN"), dict(cv2=""), dict(rv="2.0"),
            dict(remarks=""), dict(remarks="CONF# 2409999"),
            dict(assembly_type="R", cv1="8.0", rv="1.5", cv2="0.8"),
        ]
        for mixed in (False, True):
            for changes in cases:
                with self.subTest(mixed=mixed, changes=changes):
                    blank, output = self.workspace()
                    invalid = self.assembly(serial_number='SYN003', **changes)
                    locations = [make_location(assembly=self.assembly()),
                                 make_location(assembly=invalid)]
                    with self.assertRaises(ProductionExecutionError):
                        self.execute(mixed, locations, blank, output)
                    self.assertFalse(output.exists())


class CawRemainingFailureTests(unittest.TestCase):
    # Approved proof readings and the exact individual PASS box selections.
    CASES = (
        ("DCVA_CV2", "D", "1.4", "", "0.8", None, (1,)),
        ("RPZA_BUFFER", "R", "5.0", "2.2", "1.2", "2.8", (1, 2, 4, 5, 6)),
        ("RPZA_CV2", "R", "7.6", "2.5", "0.8", "5.1", (1, 2, 3)),
        ("RPZA_RV", "R", "7.6", "1.5", "1.2", "6.1", (1, 3, 4, 5, 6)),
        ("RPZA_DNO", "R", "7.6", "DNO", "1.2", None, (1, 4, 5, 6)),
    )

    workspace = CawDcvaCv1FailureTests.workspace
    execute = CawDcvaCv1FailureTests.execute

    def assembly(self, case, **changes):
        name, kind, cv1, rv, cv2, _, _ = case
        values = dict(assembly_type=kind, cv1=cv1, rv=rv, cv2=cv2,
                      remarks=f"CONF# 2409999 TECHNICIAN REPORTED {name} FAILURE")
        values.update(changes)
        return make_assembly(**values)

    def adapt(self, assembly, **kwargs):
        return build_caw_report_data(
            make_location(assembly=assembly), assembly, CONFIG,
            result="FAIL", **kwargs,
        )

    def test_negative_numeric_rv_uses_zero_and_effective_buffer(self):
        assembly = self.assembly(self.CASES[3], cv1="8.0", rv="-0.5")
        item = build_production_plan([make_location(assembly=assembly)]).items[0]
        self.assertEqual(item.buffer, Decimal("8.0"))
        self.assertEqual(caw_pdf.select_caw_failure_case(
            "R", assembly.cv1, assembly.cv2, assembly.rv,
        ), "RPZA_RV")

        blank, output = self.workspace()
        data = self.adapt(assembly)
        with patch("project_fred.caw_pdf._draw_text_box",
                   wraps=caw_pdf._draw_text_box) as drawn:
            render_caw_report(blank, output, data)
        fields = {tuple(call.args[1]): call.args[2]
                  for call in drawn.call_args_list}
        self.assertEqual(fields[tuple(R["rpza_rv"])], "0")
        self.assertEqual(fields[tuple(R["rpza_buffer"])], "8.0")
        self.assertEqual(assembly.rv, "-0.5")

    def test_proof_cases_preserve_plan_source_remark_and_confirmation(self):
        for case in self.CASES:
            with self.subTest(case=case[0]):
                assembly = self.assembly(case)
                original = vars(assembly).copy()
                item = build_production_plan([make_location(assembly=assembly)]).items[0]
                self.assertEqual(item.result, "FAIL")
                self.assertEqual(None if item.buffer is None else str(item.buffer), case[5])
                self.assertIsNone(item.rpza_branch_state)
                data = self.adapt(assembly)
                self.assertEqual((data.cv1, data.rv, data.cv2),
                                 (case[2], case[3] or None, case[4]))
                self.assertFalse(data.passed)
                self.assertEqual(data.remarks, f"TECHNICIAN REPORTED {case[0]} FAILURE")
                self.assertEqual(data.confirmation_number, "2409999")
                self.assertEqual(vars(assembly), original)
                data = self.adapt(assembly, options=CawReportOptions(confirmation_number='CF0002'))
                self.assertEqual(data.confirmation_number, 'CF0002')
                self.assertEqual(data.remarks, f"TECHNICIAN REPORTED {case[0]} FAILURE")

    def test_proof_checkbox_patterns_readings_and_flattening(self):
        from project_fred import caw_pdf

        for case in self.CASES:
            with self.subTest(case=case[0]):
                blank, output = self.workspace()
                data = self.adapt(self.assembly(case))
                with patch("project_fred.caw_pdf._draw_check", wraps=caw_pdf._draw_check) as draw, \
                     patch("project_fred.caw_pdf._draw_text_box", wraps=caw_pdf._draw_text_box) as text_box:
                    render_caw_report(blank, output, data)
                checked = [call.args[1] for call in draw.call_args_list]
                prefix = "dcva" if case[1] == "D" else "rpza"
                for family, count in (("dcva", 4), ("rpza", 6)):
                    for index in range(1, count + 1):
                        expected = 1 if family == prefix and index in case[6] else 0
                        self.assertEqual(checked.count(C[f"{family}_pass_{index}"]), expected)
                self.assertEqual(checked.count(C["overall_fail"]), 1)
                self.assertNotIn(C["overall_pass"], checked)
                fields = {tuple(call.args[1]): call.args[2] for call in text_box.call_args_list}
                self.assertEqual(fields[tuple(caw_pdf.R[f"{prefix}_cv1"])], case[2])
                self.assertEqual(fields[tuple(caw_pdf.R[f"{prefix}_cv2"])], case[4])
                if case[0] == "RPZA_DNO":
                    self.assertNotIn(tuple(caw_pdf.R["rpza_rv"]), fields)
                    self.assertNotIn(tuple(caw_pdf.R["rpza_buffer"]), fields)
                elif case[1] == "R":
                    self.assertEqual(fields[tuple(caw_pdf.R["rpza_rv"])], case[3])
                    self.assertEqual(fields[tuple(caw_pdf.R["rpza_buffer"])], case[5])
                reader = PdfReader(output)
                self.assertEqual(len(reader.pages), 1)
                self.assertFalse(reader.pages[0].get("/Annots"))
                self.assertNotIn("/AcroForm", reader.trailer["/Root"])
                self.assertIn(data.remarks, reader.pages[0].extract_text())

    def test_both_executors_generate_all_approved_cases(self):
        for mixed in (False, True):
            with self.subTest(mixed=mixed):
                blank, output = self.workspace()
                location = make_location()
                location.assemblies = [self.assembly(case, serial_number=str(i))
                                       for i, case in enumerate(self.CASES)]
                results = self.execute(mixed, [location], blank, output)
                self.assertEqual(len(results), len(self.CASES))
                for result, case in zip(results, self.CASES):
                    text = PdfReader(result.output_path).pages[0].extract_text()
                    self.assertIn(f"TECHNICIAN REPORTED {case[0]} FAILURE", text)

    def test_threshold_boundaries_and_explicit_dno(self):
        from project_fred.caw_pdf import select_caw_failure_case

        cases = (
            ("D", "1.0", "0.999", "", "DCVA_CV2"),
            ("D", "1.0", "1.0", "", None),
            ("R", "5.0", "1.0", "2.001", "RPZA_BUFFER"),
            ("R", "5.0", "1.0", "2.0", None),
            ("R", "5.0", "0.999", "2.0", "RPZA_CV2"),
            ("R", "5.0", "1.0", "1.999", "RPZA_RV"),
            ("R", "5.0", "1.0", " dno ", "RPZA_DNO"),
            ("R", "4.999", "1.0", "DNO", None),
            ("R", "5.0", "0.999", "DNO", None),
        )
        for kind, cv1, cv2, rv, expected in cases:
            with self.subTest(values=(kind, cv1, cv2, rv)):
                self.assertEqual(select_caw_failure_case(kind, cv1, cv2, rv), expected)

    def test_invalid_and_combined_cases_are_rejected_before_rendering(self):
        changes = [dict(cv1="4.8"), dict(cv2="0.8"), dict(rv="DNO", cv2="0.8"),
                   dict(cv1="5.0", rv="2.2", cv2="0.8"),
                   dict(assembly_type="D", cv1="0.8", cv2="0.8", rv="")]
        for field in ("cv1", "cv2", "rv"):
            for value in ("", " ", "invalid", "NaN", "sNaN", "Infinity", "-Infinity"):
                changes.append({field: value})
        for change in changes:
            with self.subTest(change=change):
                assembly = self.assembly(self.CASES[3], **change)
                with self.assertRaises(CawAdapterError):
                    self.adapt(assembly)
                data = self.adapt(self.assembly(self.CASES[3]))
                for name, value in change.items():
                    setattr(data, name, value)
                with self.assertRaises(CawPdfError):
                    render_caw_report("unused-blank.pdf", "unused-output.pdf", data)

    def test_all_cases_require_supplied_failure_remarks(self):
        for case in self.CASES:
            for remark in ("", " ", "CONF# 2409999"):
                with self.subTest(case=case[0], remark=remark):
                    with self.assertRaises(CawAdapterError):
                        self.adapt(self.assembly(case, remarks=remark))
            data = self.adapt(self.assembly(case))
            data.remarks = ""
            with self.assertRaises(CawPdfError):
                render_caw_report("unused-blank.pdf", "unused-output.pdf", data)

    def test_unsupported_combination_blocks_entire_batch(self):
        for mixed in (False, True):
            for change in (dict(cv2="0.8"), dict(rv="DNO", cv2="0.8"),
                           dict(remarks="CONF# 2409999"), dict(rv="")):
                with self.subTest(mixed=mixed, change=change):
                    blank, output = self.workspace()
                    location = make_location()
                    location.assemblies = [self.assembly(self.CASES[0]),
                                           self.assembly(self.CASES[3], **change)]
                    with self.assertRaises(ProductionExecutionError):
                        self.execute(mixed, [location], blank, output)
                    self.assertFalse(output.exists())


if __name__ == "__main__":
    unittest.main()
