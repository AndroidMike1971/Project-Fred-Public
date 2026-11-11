# All populated identities and identifiers in these fixtures are synthetic.
import sys
from pathlib import Path
import unittest

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))

from project_fred.filenames import FilenameError, build_report_filenames
from project_fred.models import Assembly, Location


class TestReportFilenames(unittest.TestCase):
    def test_single_service_omits_number(self):
        location = Location(
            customer='Example Site 07',
            date="06/30/2026",
            assemblies=[
                Assembly(service_type="I"),
            ],
        )

        self.assertEqual(
            build_report_filenames(location),
            ['Example Site 07 IRR 63026.pdf'],
        )

    def test_same_service_numbers_independently(self):
        location = Location(
            customer='Example Site 08',
            date="06/30/2026",
            assemblies=[
                Assembly(service_type="D"),
                Assembly(service_type="D"),
            ],
        )

        self.assertEqual(
            build_report_filenames(location),
            [
                'Example Site 08 DOM 1 63026.pdf',
                'Example Site 08 DOM 2 63026.pdf',
            ],
        )

    def test_service_categories_number_independently(self):
        location = Location(
            customer='Example Site 09',
            date="08/26/26",
            assemblies=[
                Assembly(service_type="D"),
                Assembly(service_type="F"),
                Assembly(service_type="D"),
                Assembly(service_type="F"),
                Assembly(service_type="I"),
            ],
        )

        self.assertEqual(
            build_report_filenames(location),
            [
                'Example Site 09 DOM 1 82626.pdf',
                'Example Site 09 FIRE 1 82626.pdf',
                'Example Site 09 DOM 2 82626.pdf',
                'Example Site 09 FIRE 2 82626.pdf',
                'Example Site 09 IRR 82626.pdf',
            ],
        )

    def test_unknown_service_type_stops(self):
        location = Location(
            customer='Example Site 09',
            date="08/26/2026",
            assemblies=[
                Assembly(service_type="X"),
            ],
        )

        with self.assertRaises(FilenameError):
            build_report_filenames(location)

    def test_invalid_date_stops(self):
        location = Location(
            customer='Example Site 09',
            date="sometime Tuesday",
            assemblies=[
                Assembly(service_type="D"),
            ],
        )

        with self.assertRaises(FilenameError):
            build_report_filenames(location)


if __name__ == "__main__":
    unittest.main()
