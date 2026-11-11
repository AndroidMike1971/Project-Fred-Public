# All populated identities and identifiers in these fixtures are synthetic.
import sys
from pathlib import Path
import unittest

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))

from project_fred.models import Assembly, Location


class TestProjectFredModels(unittest.TestCase):
    def test_location_can_contain_assembly(self):
        assembly = Assembly(
            service_type="F",
            assembly_type="D",
            make="WILKINS",
            model="350ADA",
            size='6"',
            serial_number='SYN001',
            location="Riser Room",
            height='18"',
            freeze_protection="IB",
            cv1="3.4",
            cv2="1.2",
        )

        location = Location(
            customer="TEST CUSTOMER",
            address='103 Example St',
            business_type="TEST",
            form="C",
            date="08/17/2026",
            time="830am",
            assemblies=[assembly],
        )

        self.assertEqual(location.customer, "TEST CUSTOMER")
        self.assertEqual(len(location.assemblies), 1)
        self.assertEqual(location.assemblies[0].serial_number, 'SYN001')


if __name__ == "__main__":
    unittest.main()
