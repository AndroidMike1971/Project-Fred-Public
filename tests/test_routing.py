# All populated identities and identifiers in these fixtures are synthetic.
import sys
from pathlib import Path
import unittest

SRC = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC))

from project_fred.models import Location
from project_fred.routing import RoutingError, route_location


class TestProductionRouting(unittest.TestCase):
    def test_c_routes_to_caw(self):
        route = route_location(Location(form="C"))

        self.assertEqual(route.code, "C")
        self.assertEqual(route.name, "Central Arkansas Water")

    def test_cc_routes_to_conway_corp(self):
        route = route_location(Location(form="CC"))

        self.assertEqual(route.code, "CC")
        self.assertEqual(route.name, "Conway Corp")

    def test_g_routes_to_generic(self):
        route = route_location(Location(form="G"))

        self.assertEqual(route.code, "G")
        self.assertEqual(route.name, "Generic")

    def test_twu_is_rejected_from_upt_router(self):
        with self.assertRaises(RoutingError):
            route_location(Location(form="TWU"))

    def test_unknown_route_is_rejected(self):
        with self.assertRaises(RoutingError):
            route_location(Location(form="XYZ"))


if __name__ == "__main__":
    unittest.main()
