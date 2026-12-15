from unittest.mock import patch

from django.core.cache import cache
from django.test import SimpleTestCase, override_settings
from redis.exceptions import ConnectionError as RedisConnectionError

from .fuel import Gap, optimize
from .route import candidates


class FuelTests(SimpleTestCase):
    def test_range_boundary(self):
        self.assertEqual(optimize(500, []), ([], 0))
        with self.assertRaises(Gap):
            optimize(500.1, [])

    def test_cheaper_ahead(self):
        stops, cost = optimize(900, [{"mile": 400, "price": 4}, {"mile": 600, "price": 3}])
        self.assertEqual([s["gallons"] for s in stops], [10, 30])
        self.assertEqual(cost, 130)

    def test_fill_at_cheapest(self):
        stops, cost = optimize(1000, [{"mile": 350, "price": 2}, {"mile": 800, "price": 4}])
        self.assertEqual([s["gallons"] for s in stops], [35, 15])
        self.assertEqual(cost, 130)

    def test_unreachable_first_stop(self):
        with self.assertRaises(Gap):
            optimize(800, [{"mile": 520, "price": 3}])

    def test_corridor(self):
        stops = candidates([(-90, 40), (-89, 40)], 53, [
            {"point": [-89.5, 40], "price": 3},
            {"point": [-89.5, 41], "price": 1}])
        self.assertEqual(len(stops), 1)
        self.assertAlmostEqual(stops[0]["mile"], 26.5)


@override_settings(PLANNER_KEY="test-key", CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}})
class ApiTests(SimpleTestCase):
    def setUp(self):
        cache.clear()
        self.client.defaults["HTTP_X_PLANNER_KEY"] = "test-key"
        self.query = {"start": "Chicago, IL", "finish": "Dallas, TX"}

    @patch("planner.route.requests.get")
    def test_route_and_cache(self, get):
        get.return_value.json.return_value = {"trip": {
            "summary": {"length": 160.9344}, "legs": [{"shape": "_p~iF~ps|U_ulLnnqC"}]}}
        data = self.client.get("/private/fuel-planner/api/route", self.query).json()
        self.assertEqual(data["total_spent_usd"], 0)
        self.assertIsNone(data["fuel_consumed_cost_usd"])
        self.assertContains(self.client.get(data["map_url"]), "Fuel plan")
        self.query["initial_price"] = "3"
        data = self.client.get("/private/fuel-planner/api/route", self.query).json()
        self.assertEqual(data["fuel_consumed_cost_usd"], 30)
        get.assert_called_once()

    def test_invalid(self):
        for query in [{}, dict(self.query, start="Toronto, ON"), dict(self.query, initial_price="NaN")]:
            self.assertEqual(self.client.get("/private/fuel-planner/api/route", query).status_code, 400)


    def test_planner_prefill_and_examples(self):
        response = self.client.get("/private/fuel-planner", self.query)
        self.assertContains(response, 'value="Chicago, IL"')
        self.assertContains(response, 'value="Dallas, TX"')
        self.assertContains(response, 'data-start=', count=3)

    def test_city_suggestions(self):
        self.assertEqual(self.client.get("/private/fuel-planner/api/cities?q=c").json(), [])
        self.assertIn("CHICAGO, IL", self.client.get("/private/fuel-planner/api/cities?q=chicago").json())

    def test_direct_access_blocked(self):
        response = self.client.get("/private/fuel-planner", HTTP_X_PLANNER_KEY="")
        self.assertEqual(response.status_code, 404)

    @patch("planner.views.cache.get", side_effect=RedisConnectionError("private connection details"))
    def test_storage_outage_returns_safe_json(self, get):
        with self.assertLogs("planner.views", level="ERROR") as logs:
            response = self.client.get("/private/fuel-planner/api/route", self.query)
        self.assertEqual(response.status_code, 503)
        self.assertIn("Route storage is unavailable", response.json()["error"])
        self.assertNotIn("private connection details", response.content.decode())
        self.assertNotIn("private connection details", " ".join(logs.output))

    @patch("planner.views.cache.set", side_effect=PermissionError("Read-only file system"))
    @patch("planner.views.road", return_value=([[-90, 40], [-89, 40]], 100))
    def test_storage_write_failure_returns_json(self, road, cache_set):
        with self.assertLogs("planner.views", level="ERROR"):
            response = self.client.get("/private/fuel-planner/api/route", self.query)
        self.assertEqual(response.status_code, 503)
        self.assertIn("Route storage is unavailable", response.json()["error"])

    @patch("planner.views.cache.get", side_effect=RedisConnectionError("Unavailable"))
    def test_map_storage_failure_returns_json(self, get):
        with self.assertLogs("planner.views", level="ERROR"):
            response = self.client.get("/private/fuel-planner/map/" + "a" * 64)
        self.assertEqual(response.status_code, 503)
        self.assertIn("Route storage is unavailable", response.json()["error"])
