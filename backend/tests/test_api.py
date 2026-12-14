"""Integration tests for the API, using an isolated temporary SQLite database.

Run from the project root:  python -m unittest discover -s backend/tests -v
"""
import datetime as dt
import os
import sys
import tempfile
import unittest

BACKEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, BACKEND_DIR)
# Must be set before db/app are used so tests never touch the real database.
os.environ["TRAVEL_DB"] = os.path.join(tempfile.mkdtemp(), "test.db")

import db  # noqa: E402
from app import create_app  # noqa: E402


def iso_days_from_now(days):
    return (dt.date.today() + dt.timedelta(days=days)).isoformat()


class TravelApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.client = create_app().test_client()

    def get_json(self, path):
        response = self.client.get(path)
        self.assertEqual(response.status_code, 200, response.get_data(as_text=True))
        return response.get_json()

    def first_flight(self):
        return self.get_json("/api/flights")["results"][0]

    def first_hotel(self):
        return self.get_json("/api/hotels?sort=price")["results"][0]

    def hotel_rooms(self, hotel_id):
        return self.get_json(f"/api/hotels/{hotel_id}")["rooms_available"]

    def hotel_booking(self, hotel, check_in, check_out, quantity=1, email="guest@example.com"):
        return self.client.post("/api/bookings", json={
            "kind": "hotel", "item_id": hotel["id"], "customer_name": "Test Guest",
            "customer_email": email, "quantity": quantity,
            "start_date": check_in, "end_date": check_out,
        })

    # ----- catalogue -----

    def test_seed_data_is_available(self):
        self.assertEqual(self.get_json("/api/health"), {"status": "ok"})
        self.assertGreater(self.get_json("/api/flights")["count"], 0)
        self.assertGreater(self.get_json("/api/hotels")["count"], 0)

    def test_flight_filters_and_sorting(self):
        data = self.get_json("/api/flights?origin=del&destination=BOM&sort=price")
        self.assertGreater(data["count"], 0)
        prices = [f["price"] for f in data["results"]]
        self.assertEqual(prices, sorted(prices))
        self.assertTrue(all(f["origin"] == "DEL" and f["destination"] == "BOM" for f in data["results"]))

    def test_hotel_star_filter(self):
        data = self.get_json("/api/hotels?min_stars=5")
        self.assertTrue(all(h["stars"] >= 5 for h in data["results"]))

    def test_bad_date_filter_is_rejected(self):
        response = self.client.get("/api/flights?date=not-a-date")
        self.assertEqual(response.status_code, 400)
        self.assertIn("error", response.get_json())

    def test_unknown_api_route_returns_json_404(self):
        response = self.client.get("/api/nope")
        self.assertEqual(response.status_code, 404)
        self.assertIn("error", response.get_json())

    # ----- flight bookings -----

    def test_flight_booking_updates_seats_and_total(self):
        flight = self.first_flight()
        response = self.client.post("/api/bookings", json={
            "kind": "flight", "item_id": flight["id"], "customer_name": "Asha Rao",
            "customer_email": "asha@example.com", "quantity": 2,
        })
        self.assertEqual(response.status_code, 201)
        booking = response.get_json()
        self.assertEqual(booking["total_price"], round(flight["price"] * 2, 2))
        self.assertEqual(booking["status"], "confirmed")

        after = next(f for f in self.get_json("/api/flights")["results"] if f["id"] == flight["id"])
        self.assertEqual(after["seats_available"], flight["seats_available"] - 2)

    # ----- hotel bookings -----

    def test_hotel_booking_prices_by_nights_and_rooms(self):
        hotel = self.first_hotel()
        response = self.hotel_booking(hotel, iso_days_from_now(1), iso_days_from_now(4), quantity=2)
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.get_json()["total_price"], round(hotel["price_per_night"] * 3 * 2, 2))

    def test_checkout_before_checkin_is_rejected(self):
        response = self.hotel_booking(self.first_hotel(), iso_days_from_now(5), iso_days_from_now(3))
        self.assertEqual(response.status_code, 400)

    def test_past_checkin_is_rejected(self):
        response = self.hotel_booking(self.first_hotel(), iso_days_from_now(-2), iso_days_from_now(1))
        self.assertEqual(response.status_code, 400)

    def test_overbooking_is_rejected_with_conflict(self):
        hotel = self.first_hotel()
        with db.transaction() as conn:
            conn.execute("UPDATE hotels SET rooms_available = 1 WHERE id = ?", (hotel["id"],))
        response = self.hotel_booking(hotel, iso_days_from_now(1), iso_days_from_now(2), quantity=2)
        self.assertEqual(response.status_code, 409)

    def test_invalid_email_is_rejected(self):
        response = self.client.post("/api/bookings", json={
            "kind": "hotel", "item_id": self.first_hotel()["id"], "customer_name": "Bad Email",
            "customer_email": "not-an-email", "quantity": 1,
            "start_date": iso_days_from_now(1), "end_date": iso_days_from_now(2),
        })
        self.assertEqual(response.status_code, 400)

    def test_non_json_body_is_rejected(self):
        response = self.client.post("/api/bookings", data="hello", content_type="text/plain")
        self.assertEqual(response.status_code, 400)

    # ----- lookup and cancellation -----

    def test_bookings_listed_by_email(self):
        email = "lookup-test@example.com"
        booking = self.hotel_booking(self.first_hotel(), iso_days_from_now(2), iso_days_from_now(3),
                                     email=email).get_json()
        refs = [b["reference"] for b in self.get_json(f"/api/bookings?email={email}")["results"]]
        self.assertIn(booking["reference"], refs)

    def test_cancel_requires_matching_email_and_releases_rooms(self):
        hotel = self.first_hotel()
        rooms_before = self.hotel_rooms(hotel["id"])
        booking = self.hotel_booking(hotel, iso_days_from_now(6), iso_days_from_now(8),
                                     email="cancel-me@example.com").get_json()
        self.assertEqual(self.hotel_rooms(hotel["id"]), rooms_before - 1)

        wrong = self.client.post(f"/api/bookings/{booking['reference']}/cancel",
                                 json={"email": "someone-else@example.com"})
        self.assertEqual(wrong.status_code, 404)

        right = self.client.post(f"/api/bookings/{booking['reference']}/cancel",
                                 json={"email": "cancel-me@example.com"})
        self.assertEqual(right.status_code, 200)
        self.assertEqual(right.get_json()["status"], "cancelled")
        self.assertEqual(self.hotel_rooms(hotel["id"]), rooms_before)

        again = self.client.post(f"/api/bookings/{booking['reference']}/cancel",
                                 json={"email": "cancel-me@example.com"})
        self.assertEqual(again.status_code, 409)


if __name__ == "__main__":
    unittest.main()
