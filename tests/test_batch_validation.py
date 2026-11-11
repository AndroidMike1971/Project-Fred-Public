# All populated identities and identifiers in these fixtures are synthetic.
import sys
from pathlib import Path
import unittest

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))

from project_fred.batch_validation import validate_batch
from project_fred.models import Assembly, Location


def valid_assembly(**overrides):
    values = {
        "service_type": "F",
        "assembly_type": "D",
        "make": "WILKINS",
        "model": "350ADA",
        "size": '6"',
        "serial_number": 'SYN001',
        "location": "Riser Room",
        "height": '18"',
        "freeze_protection": "IB",
        "cv1": "3.4",
        "rv": "",
        "cv2": "1.2",
        "remarks": "",
    }

    values.update(overrides)
    return Assembly(**values)


def valid_location(**overrides):
    values = {
        "customer": "TEST CUSTOMER",
        "address": '103 Example St\nExample City 01, AR 00000',
        "business_type": "COMMERCIAL",
        "form": "C",
        "date": "08/26/2026",
        "time": "0800am",
        "assemblies": [valid_assembly()],
    }

    values.update(overrides)
    return Location(**values)


class TestBatchValidation(unittest.TestCase):
    def test_valid_batch_is_ready(self):
        validation = validate_batch([valid_location()])

        self.assertTrue(validation.ready)
        self.assertEqual(validation.issues, [])

    def test_collects_multiple_blockers(self):
        bad_assembly = valid_assembly(
            serial_number="",
            assembly_type="R",
            cv1="8.0",
            rv="",
        )

        location = valid_location(
            customer="",
            assemblies=[bad_assembly],
        )

        validation = validate_batch([location])

        messages = [str(issue) for issue in validation.issues]

        self.assertFalse(validation.ready)
        self.assertTrue(
            any("Customer" in message for message in messages)
        )
        self.assertTrue(
            any("SN" in message for message in messages)
        )
        self.assertTrue(
            any("RV reading is missing" in message for message in messages)
        )

    def test_invalid_form_is_blocked(self):
        location = valid_location(form="XYZ")

        validation = validate_batch([location])

        self.assertFalse(validation.ready)
        self.assertTrue(
            any(issue.field == "Form" for issue in validation.issues)
        )

    def test_location_without_assemblies_is_blocked(self):
        location = valid_location(assemblies=[])

        validation = validate_batch([location])

        self.assertFalse(validation.ready)
        self.assertTrue(
            any(issue.field == "Assemblies" for issue in validation.issues)
        )

    def test_valid_fail_with_remark_does_not_block_batch(self):
        assembly = valid_assembly(
            cv1="0.8",
            cv2="1.4",
            remarks="CV1 FAILED",
        )

        location = valid_location(assemblies=[assembly])

        validation = validate_batch([location])

        self.assertTrue(validation.ready)


if __name__ == "__main__":
    unittest.main()
