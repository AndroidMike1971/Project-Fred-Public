# All populated identities and identifiers in these fixtures are synthetic.
import sys
from pathlib import Path
import unittest

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))

import project_fred


class TestProjectFredFoundation(unittest.TestCase):
    def test_package_version(self):
        self.assertEqual(project_fred.__version__, "0.1.0")


if __name__ == "__main__":
    unittest.main()
