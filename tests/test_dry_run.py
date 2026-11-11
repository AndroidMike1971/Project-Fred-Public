# All populated identities and identifiers in these fixtures are synthetic.
import sys
from pathlib import Path
import unittest

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))

from project_fred.dry_run import run_dry_run


VALID_TEMPLATE = """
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
Remarks:
"""


BLOCKED_TEMPLATE = """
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
SN:
Loc: Riser Room
Ht: 18"
FP: IB

CV1: 3.4
RV:
CV2: 1.2
Remarks:
"""


class TestDryRun(unittest.TestCase):
    def test_ready_plan_is_rendered(self):
        output = run_dry_run(VALID_TEMPLATE)

        self.assertIn("PROJECT FRED DRY RUN", output)
        self.assertIn("Route: Central Arkansas Water", output)
        self.assertIn("Result: PASS", output)
        self.assertIn('Example Site 01 FIRE 82626.pdf', output)
        self.assertIn("STATUS: READY FOR PRODUCTION", output)

    def test_blockers_produce_stop_output(self):
        output = run_dry_run(BLOCKED_TEMPLATE)

        self.assertIn("STATUS: STOP", output)
        self.assertIn("SN", output)
        self.assertNotIn("STATUS: READY FOR PRODUCTION", output)


if __name__ == "__main__":
    unittest.main()
