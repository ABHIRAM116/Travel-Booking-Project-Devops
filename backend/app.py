"""Application tier (HTTP API): routing and JSON in/out.

Business rules live in services.py and SQL lives in db.py. This module only
translates HTTP requests into service calls and results back into JSON.
It also serves the frontend static files so the whole app runs on one port.
"""
import os

from flask import Flask, jsonify, request, send_from_directory

import db
import services
from services import AppError

FRONTEND_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "frontend"))


def _results(rows):
    return jsonify({"count": len(rows), "results": rows})


def _json_body():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        raise AppError("Request body must be a JSON object")
    return payload


def create_app():
    db.init_db()
    app = Flask(__name__)

    @app.errorhandler(AppError)
    def handle_app_error(err):
        return jsonify(error=str(err)), err.status

    @app.errorhandler(404)
    def handle_not_found(_err):
        if request.path.startswith("/api/"):
            return jsonify(error="Endpoint not found"), 404
        return "Not found", 404

    # ----- frontend -----
    @app.get("/")
    def index():
        return send_from_directory(FRONTEND_DIR, "index.html")

    @app.get("/<path:filename>")
    def static_files(filename):
        return send_from_directory(FRONTEND_DIR, filename)

    # ----- API -----
    @app.get("/api/health")
    def health():
        return jsonify(status="ok")

    @app.get("/api/destinations")
    def destinations():
        return jsonify(services.list_destinations())

    @app.get("/api/flights")
    def flights():
        q = request.args
        rows = services.search_flights(
            origin=q.get("origin", ""),
            destination=q.get("destination", ""),
            date=q.get("date", ""),
            max_price=q.get("max_price", ""),
            sort=q.get("sort", "departure"),
        )
        return _results(rows)

    @app.get("/api/hotels")
    def hotels():
        q = request.args
        rows = services.search_hotels(
            city=q.get("city", ""),
            min_stars=q.get("min_stars", ""),
            max_price=q.get("max_price", ""),
            sort=q.get("sort", "price"),
        )
        return _results(rows)

    @app.get("/api/hotels/<int:hotel_id>")
    def hotel_detail(hotel_id):
        return jsonify(services.get_hotel(hotel_id))

    @app.get("/api/bookings")
    def bookings():
        rows = services.list_bookings(request.args.get("email", ""))
        return _results(rows)

    @app.post("/api/bookings")
    def create_booking():
        booking = services.create_booking(_json_body())
        return jsonify(booking), 201

    @app.post("/api/bookings/<reference>/cancel")
    def cancel_booking(reference):
        booking = services.cancel_booking(reference, _json_body().get("email"))
        return jsonify(booking)

    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=int(os.environ.get("PORT", 5000)), debug=True)
