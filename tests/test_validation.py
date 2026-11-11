# All populated identities and identifiers in these fixtures are synthetic.
import sys
from pathlib import Path
import unittest
from decimal import Decimal

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))

from project_fred.models import Assembly
from project_fred.validation import validate_assembly, validate_assembly_for_form


class TestAssemblyValidation(unittest.TestCase):
    def test_zero_floor_preserves_source_and_uses_effective_values(self):
        cases = (
            ("D", "-0.1", "", "1.0", "C", None),
            ("D", "1.0", "", "-0.5", "CC", None),
            ("R", "8.0", "-0.5", "1.0", "G", Decimal("8.0")),
            ("R", "-3.0", "", "1.0", "C", None),
            ("R", "-0.0", "", "1.0", "CC", None),
        )
        for kind, cv1, rv, cv2, form, buffer in cases:
            with self.subTest(kind=kind, cv1=cv1, rv=rv, cv2=cv2, form=form):
                assembly = Assembly(assembly_type=kind, cv1=cv1, rv=rv, cv2=cv2,
                                    remarks="CV1 or CV2 or RV below minimum.")
                result = validate_assembly_for_form(assembly, form)
                self.assertTrue(result.ready)
                self.assertEqual(result.result, "FAIL")
                self.assertEqual(result.buffer, buffer)
                self.assertEqual((assembly.cv1, assembly.rv, assembly.cv2),
                                 (cv1, rv, cv2))
                if kind == "R" and not rv:
                    self.assertEqual(result.rpza_branch_state, "NOT_APPLICABLE")

    def test_conway_cv1_termination(self):
        assembly = Assembly(assembly_type="R", cv1="4.8", rv="", cv2="1.0",
                            remarks="CV1 below minimum.")
        result = validate_assembly_for_form(assembly, "CC")
        self.assertTrue(result.ready)
        self.assertEqual(result.result, "FAIL")
        self.assertIsNone(result.buffer)
        self.assertEqual(result.rpza_branch_state, "NOT_APPLICABLE")
        self.assertEqual(result.rpza_branch_reason, "CV1_FAILED")
        self.assertEqual(assembly.remarks, "CV1 below minimum.")

    def test_conway_cv1_termination_rejects_invalid_or_combined_inputs(self):
        changes = [dict(rv=value) for value in ("2.0", "DNO", "NaN")]
        changes += [dict(cv2=value) for value in ("", "bad", "0.9", "NaN", "sNaN", "Infinity", "-Infinity")]
        changes += [dict(cv1=value) for value in ("", "bad", "NaN", "sNaN", "Infinity", "-Infinity")]
        changes += [dict(remarks=value) for value in ("", " ", "CONF #123", "Confirmation: 123")]
        for change in changes:
            with self.subTest(change=change):
                values = dict(assembly_type="R", cv1="4.8", rv="", cv2="1.2",
                              remarks="CV1 below minimum.")
                values.update(change)
                result = validate_assembly_for_form(Assembly(**values), "CC")
                self.assertFalse(result.ready)
                self.assertIsNone(result.rpza_branch_state)

    def test_conway_cv1_threshold_and_route_isolation(self):
        assembly = Assembly(assembly_type="R", cv1="5.0", rv="2.0", cv2="1.0")
        result = validate_assembly_for_form(assembly, "CC")
        self.assertEqual(result.result, "PASS")
        self.assertEqual(result.buffer, Decimal("3.0"))
        self.assertIsNone(result.rpza_branch_state)
        assembly.cv1, assembly.rv, assembly.cv2 = "4.8", "", ""
        self.assertTrue(validate_assembly_for_form(assembly, "C").ready)
        self.assertFalse(validate_assembly_for_form(assembly, "CC").ready)
        self.assertFalse(validate_assembly_for_form(assembly, "G").ready)
        assembly.rv, assembly.cv2, assembly.remarks = "2.0", "1.0", "CV1 failed"
        self.assertTrue(validate_assembly_for_form(assembly, "G").ready)
        self.assertFalse(validate_assembly_for_form(assembly, "CC").ready)

    def test_conway_dno_is_distinct_from_missing_rv(self):
        assembly = Assembly(assembly_type="R", cv1="7.6", rv="DNO", cv2="1.2",
                            remarks="Relief valve did not open.")
        result = validate_assembly_for_form(assembly, "CC")
        self.assertTrue(result.ready)
        self.assertEqual(result.result, "FAIL")
        self.assertIsNone(result.buffer)
        self.assertIsNone(result.rpza_branch_state)
        assembly.rv = ""
        self.assertFalse(validate_assembly_for_form(assembly, "CC").ready)

    def test_non_finite_readings_are_blocked(self):
        for assembly_type, fields in (("D", ("cv1", "cv2")),
                                      ("R", ("cv1", "rv", "cv2"))):
            for field in fields:
                for value in ("NaN", "sNaN", "Infinity", "-Infinity"):
                    with self.subTest(assembly_type=assembly_type,
                                      field=field, value=value):
                        assembly = Assembly(
                            assembly_type=assembly_type,
                            cv1="8.0",
                            rv="3.0" if assembly_type == "R" else "",
                            cv2="2.0",
                        )
                        setattr(assembly, field, value)

                        validation = validate_assembly(assembly)

                        self.assertIsNone(validation.result)
                        self.assertIsNone(validation.buffer)
                        self.assertFalse(validation.ready)
                        self.assertEqual(validation.blockers, [
                            f"{field.upper()} reading is not finite: {value!r}."
                        ])

    def test_caw_cv1_failure_branch_rejects_non_finite_readings(self):
        for field in ("cv1", "cv2"):
            for value in ("NaN", "sNaN", "Infinity", "-Infinity"):
                with self.subTest(field=field, value=value):
                    assembly = Assembly(
                        assembly_type="R", cv1="4.0", rv="", cv2="2.0",
                    )
                    setattr(assembly, field, value)

                    validation = validate_assembly_for_form(assembly, "C")

                    self.assertIsNone(validation.result)
                    self.assertIsNone(validation.rpza_branch_state)
                    self.assertFalse(validation.ready)
                    self.assertEqual(validation.blockers, [
                        f"{field.upper()} reading is not finite: {value!r}."
                    ])

    def test_dc_pass(self):
        assembly = Assembly(
            assembly_type="D",
            cv1="1.0",
            cv2="1.0",
        )

        validation = validate_assembly(assembly)

        self.assertEqual(validation.result, "PASS")
        self.assertTrue(validation.ready)
        self.assertEqual(validation.blockers, [])

    def test_dc_fail_with_remark(self):
        assembly = Assembly(
            assembly_type="D",
            cv1="0.8",
            cv2="1.4",
            remarks="CV1 FAILED",
        )

        validation = validate_assembly(assembly)

        self.assertEqual(validation.result, "FAIL")
        self.assertTrue(validation.ready)

    def test_dc_fail_without_remark_is_blocked(self):
        assembly = Assembly(
            assembly_type="D",
            cv1="0.8",
            cv2="1.4",
        )

        validation = validate_assembly(assembly)

        self.assertEqual(validation.result, "FAIL")
        self.assertFalse(validation.ready)
        self.assertIn(
            "FAIL result requires a specific failure reason in Remarks.",
            validation.blockers,
        )

    def test_rpza_pass_and_buffer(self):
        assembly = Assembly(
            assembly_type="R",
            cv1="8.2",
            rv="3.1",
            cv2="2.0",
        )

        validation = validate_assembly(assembly)

        self.assertEqual(validation.result, "PASS")
        self.assertEqual(validation.buffer, Decimal("5.1"))
        self.assertTrue(validation.ready)

    def test_rpza_buffer_failure(self):
        assembly = Assembly(
            assembly_type="R",
            cv1="5.5",
            rv="3.0",
            cv2="1.5",
            remarks="BUFFER BELOW 3.0 PSI",
        )

        validation = validate_assembly(assembly)

        self.assertEqual(validation.result, "FAIL")
        self.assertEqual(validation.buffer, Decimal("2.5"))
        self.assertTrue(validation.ready)

    def test_missing_reading_stops_validation(self):
        assembly = Assembly(
            assembly_type="R",
            cv1="8.0",
            rv="",
            cv2="2.0",
        )

        validation = validate_assembly(assembly)

        self.assertIsNone(validation.result)
        self.assertFalse(validation.ready)
        self.assertIn("RV reading is missing.", validation.blockers)


if __name__ == "__main__":
    unittest.main()
