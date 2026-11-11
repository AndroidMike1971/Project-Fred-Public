# All populated identities and identifiers in these fixtures are synthetic.
import sys
from pathlib import Path
import unittest

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))

from project_fred.parser import parse_upt


SAMPLE_TEMPLATE = """
==================================================
LOCATION 1
==================================================

Customer: Example Site 01
Address: 101 Example St
Example City 01, AR 00000
Type: COMMERCIAL
Form: (C / CC / G) C
Date: 08/26/2026
Time: 0800am

#1
F/D/I: F
R/D: D
Make: WILKINS
Model: 350ADA
Size: 6"
SN: SYN001
Loc: Riser Room
Ht: 18"
FP: IB

CV1: 3.4
RV:
CV2: 1.2
Remarks: CONF# 1234567

--------------------------------------------------

#2
F/D/I: D
R/D: R
Make: WATTS
Model: 957
Size: 2"
SN: SYN020
Loc: Mechanical Room
Ht: 24"
FP: HB

CV1: 8.2
RV: 3.1
CV2: 2.0
Remarks:
"""


class TestUniversalProductionTemplateParser(unittest.TestCase):
    def test_parse_location_and_assemblies(self):
        locations = parse_upt(SAMPLE_TEMPLATE)

        self.assertEqual(len(locations), 1)

        location = locations[0]

        self.assertEqual(location.customer, 'Example Site 01')
        self.assertEqual(
            location.address,
            '101 Example St\nExample City 01, AR 00000',
        )
        self.assertEqual(location.business_type, "COMMERCIAL")
        self.assertEqual(location.form, "C")
        self.assertEqual(len(location.assemblies), 2)

        first = location.assemblies[0]

        self.assertEqual(first.service_type, "F")
        self.assertEqual(first.assembly_type, "D")
        self.assertEqual(first.serial_number, 'SYN001')
        self.assertEqual(first.cv1, "3.4")
        self.assertEqual(first.rv, "")
        self.assertEqual(first.cv2, "1.2")
        self.assertEqual(first.remarks, "CONF# 1234567")

        second = location.assemblies[1]

        self.assertEqual(second.assembly_type, "R")
        self.assertEqual(second.rv, "3.1")


if __name__ == "__main__":
    unittest.main()
