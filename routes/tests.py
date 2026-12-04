from unittest.mock import patch

from django.test import SimpleTestCase

from .geo import parse_location
from .services import RoutingError, plan_fuel_stops


class PlanFuelStopsTests(SimpleTestCase):
    def test_short_trip_needs_no_stop(self):
        # Full tank covers anything up to 500 miles
        self.assertEqual(plan_fuel_stops([(100, 3.0, "A")], 450), [])

    def test_fills_up_at_cheap_station_and_tops_up_at_pricey_one(self):
        # 900-mile trip: fill the tank at cheap A, buy only the small remainder at pricey B
        stations = [(300, 3.0, "A"), (600, 5.0, "B")]
        stops = plan_fuel_stops(stations, 900)
        self.assertEqual([(s["station"], round(s["gallons"], 1)) for s in stops], [("A", 30.0), ("B", 10.0)])
        self.assertAlmostEqual(sum(s["cost"] for s in stops), 140)

    def test_buys_only_enough_to_reach_cheaper_station(self):
        # At A (expensive) buy just enough to reach B (cheap), then fill at B
        stations = [(400, 5.0, "A"), (600, 3.0, "B")]
        stops = plan_fuel_stops(stations, 1000)
        self.assertEqual([(s["station"], round(s["gallons"], 1)) for s in stops], [("A", 10.0), ("B", 40.0)])

    def test_gap_too_long_raises(self):
        with self.assertRaises(RoutingError):
            plan_fuel_stops([(100, 3.0, "A")], 1000)


class ParseLocationTests(SimpleTestCase):
    def test_city_and_coords(self):
        lat, lon = parse_location("Dallas, TX")
        self.assertAlmostEqual(lat, 32.8, delta=0.3)
        self.assertEqual(parse_location("40.7, -74.0"), (40.7, -74.0))

    def test_rejects_outside_usa(self):
        with self.assertRaises(ValueError):
            parse_location("51.5, -0.12")  # London


class RouteApiTests(SimpleTestCase):
    def test_bad_input_is_400(self):
        resp = self.client.post("/api/route/", {"start": "Nowhere, ZZ", "finish": "Dallas, TX"}, content_type="application/json")
        self.assertEqual(resp.status_code, 400)

    @patch("routes.views.plan_trip", return_value={"fuel_stops": []})
    def test_ok_adds_map_url(self, _):
        resp = self.client.post("/api/route/", {"start": "Dallas, TX", "finish": "Austin, TX"}, content_type="application/json")
        self.assertEqual(resp.status_code, 200)
        self.assertIn("/map/?start=", resp.json()["map_url"])

    def test_api_rejects_missing_body(self):
        self.assertEqual(self.client.post("/api/route/", "oops", content_type="application/json").status_code, 400)
        self.assertEqual(self.client.get("/api/route/").status_code, 405)
