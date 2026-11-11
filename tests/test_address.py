# All populated identities and identifiers in these fixtures are synthetic.
import unittest

from project_fred.address import (
    AddressParseError,
    parse_address,
)


class AddressTests(unittest.TestCase):

    def test_standard_two_line_address(self):
        result = parse_address(
            '101 Example St\nExample City 01, AR 00000'
        )

        self.assertEqual(result.street, '101 Example St')
        self.assertEqual(result.city, 'Example City 01')
        self.assertEqual(result.state, "AR")
        self.assertEqual(result.postal_code, '00000')


    def test_zip_plus_four_is_supported(self):
        result = parse_address(
            '102 Example St\nExample City 02, AR 00000-0000'
        )

        self.assertEqual(result.city, 'Example City 02')
        self.assertEqual(result.state, "AR")
        self.assertEqual(result.postal_code, '00000-0000')


    def test_multiple_street_lines_are_preserved(self):
        result = parse_address(
            '102 Example St\nBUILDING B\nExample City 03, AR 00000'
        )

        self.assertEqual(
            result.street,
            '102 Example St BUILDING B',
        )


    def test_unrecognized_address_stops(self):
        with self.assertRaises(AddressParseError):
            parse_address(
                '101 Example St\nExample City 01 ARKANSAS'
            )


if __name__ == "__main__":
    unittest.main()
