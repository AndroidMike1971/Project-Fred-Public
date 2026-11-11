# All populated identities and identifiers in these fixtures are synthetic.
import sys
from pathlib import Path
import unittest
from decimal import Decimal

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))

from project_fred.models import Assembly, Location
from project_fred.production_plan import (
    ProductionPlanError,
    build_production_plan,
)


def make_dc(serial: str, cv1: str = "2.0", cv2: str = "1.5"):
    return Assembly(
        service_type="D",
        assembly_type="D",
        make="AMES",
        model="2000B",
        size='3/4"',
        serial_number=serial,
        location="Mechanical Room",
        height='24"',
        freeze_protection="IB",
        cv1=cv1,
        cv2=cv2,
    )


class TestProductionPlan(unittest.TestCase):
    def test_builds_complete_plan(self):
        location = Location(
            customer="TEST CUSTOMER",
            address='103 Example St',
            business_type="COMMERCIAL",
            form="C",
            date="08/26/2026",
            time="0800am",
            assemblies=[
                make_dc('SYN022'),
                make_dc('SYN023'),
            ],
        )

        plan = build_production_plan([location])

        self.assertEqual(len(plan.items), 2)

        self.assertEqual(
            plan.items[0].route_name,
            "Central Arkansas Water",
        )
        self.assertEqual(plan.items[0].result, "PASS")
        self.assertEqual(
            plan.items[0].filename,
            "TEST CUSTOMER DOM 1 82626.pdf",
        )
        self.assertEqual(
            plan.items[1].filename,
            "TEST CUSTOMER DOM 2 82626.pdf",
        )

    def test_valid_fail_is_included_in_plan(self):
        assembly = make_dc(
            serial='SYN008',
            cv1="0.8",
            cv2="1.5",
        )
        assembly.remarks = "CV1 FAILED"

        location = Location(
            customer='Example Site 16',
            address='103 Example St',
            business_type="COMMERCIAL",
            form="G",
            date="08/26/2026",
            time="0900am",
            assemblies=[assembly],
        )

        plan = build_production_plan([location])

        self.assertEqual(plan.items[0].result, "FAIL")
        self.assertEqual(plan.items[0].route_code, "G")

    def test_rpza_buffer_is_preserved(self):
        assembly = Assembly(
            service_type="F",
            assembly_type="R",
            make="WATTS",
            model="957",
            size='3"',
            serial_number='SYN021',
            location="Riser Room",
            height='18"',
            freeze_protection="IB",
            cv1="8.2",
            rv="3.1",
            cv2="2.0",
        )

        location = Location(
            customer='Example Site 17',
            address='103 Example St',
            business_type="COMMERCIAL",
            form="CC",
            date="08/26/2026",
            time="1000am",
            assemblies=[assembly],
        )

        plan = build_production_plan([location])

        self.assertEqual(plan.items[0].result, "PASS")
        self.assertEqual(plan.items[0].buffer, Decimal("5.1"))

    def test_batch_blocker_prevents_plan(self):
        assembly = make_dc(serial="")

        location = Location(
            customer='Example Site 18',
            address='103 Example St',
            business_type="COMMERCIAL",
            form="C",
            date="08/26/2026",
            time="1100am",
            assemblies=[assembly],
        )

        with self.assertRaises(ProductionPlanError) as context:
            build_production_plan([location])

        self.assertTrue(
            any("SN" in issue for issue in context.exception.issues)
        )

    def test_bad_date_prevents_plan(self):
        location = Location(
            customer='Example Site 19',
            address='103 Example St',
            business_type="COMMERCIAL",
            form="G",
            date="Tuesday sometime",
            time="1200pm",
            assemblies=[make_dc('SYN024')],
        )

        with self.assertRaises(ProductionPlanError):
            build_production_plan([location])


if __name__ == "__main__":
    unittest.main()
