# Wanderlust Travel: a three-tier booking web app

A small flight and hotel booking app built as a three-tier system:

| Tier | Technology | Location | Responsibility |
|---|---|---|---|
| 1. Presentation | HTML, CSS, vanilla JavaScript | `frontend/` | Search forms, result cards, booking dialog, live price summary, "My Bookings" |
| 2. Application / logic | Python, Flask | `backend/app.py` (HTTP), `backend/services.py` (rules) | JSON API, validation, pricing, inventory and cancellation rules |
| 3. Data | SQLite | `backend/db.py`, file `data/travel.db` | Schema, seed data, transactions |

Each tier only talks to the one next to it. The browser calls the JSON API, the routes call the service layer, and the service layer runs SQL through `db.py`.

## Features

- **Flights:** filter by origin, destination, date and max price; sort by departure time or price. Shows live seat counts.
- **Hotels:** filter by city, minimum stars and max nightly price; sort by price, rating or name.
- **Booking:** a dialog with live total calculation. Hotel check-out auto-adjusts when check-in changes. Bookings get a reference such as `WL3F9A2C`.
- **Inventory:** booking decrements seats or rooms atomically. Cancelling releases them again.
- **My bookings:** look up trips by email, then cancel with confirmation.
- **Validation:** name and email checks, date ordering, a 30-night stay limit, passenger and room limits, and conflict errors when inventory runs out.

## Run it locally

Requires Python 3.10 or newer.

```bash
cd travel-booking-app
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.txt
python backend/app.py
```

Open <http://127.0.0.1:5000>. The first start creates `data/travel.db` and seeds sample flights (dated relative to today) and hotels.

To reset the data, delete `data/travel.db` and restart.

## Run the tests

```bash
python -m unittest discover -s backend/tests -v
```

The tests use a temporary database, so they never touch `data/travel.db`.

## API reference

All responses are JSON. Errors look like `{"error": "message"}`.

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | Liveness check |
| GET | `/api/destinations` | Airport codes and hotel cities for autocomplete |
| GET | `/api/flights?origin=&destination=&date=&max_price=&sort=` | Search flights (`sort`: `departure` or `price`) |
| GET | `/api/hotels?city=&min_stars=&max_price=&sort=` | Search hotels (`sort`: `price`, `stars` or `name`) |
| GET | `/api/hotels/<id>` | Hotel details |
| POST | `/api/bookings` | Create a booking (body below) |
| GET | `/api/bookings?email=` | List bookings for an email |
| POST | `/api/bookings/<reference>/cancel` | Cancel a booking; body `{"email": "..."}` must match |

Booking body:

```json
{
  "kind": "flight",
  "item_id": 1,
  "customer_name": "Asha Rao",
  "customer_email": "asha@example.com",
  "quantity": 2,
  "start_date": "2026-12-20",
  "end_date": "2026-12-25"
}
```

For `kind: "flight"`, the dates are taken from the flight and can be omitted. For `kind: "hotel"`, `start_date` is check-in and `end_date` is check-out, and `quantity` is the number of rooms.

Status codes: `201` created, `400` validation error, `404` not found, `409` conflict (for example, sold out or already cancelled).

## Project structure

```
travel-booking-app/
├── README.md
├── requirements.txt
├── backend/
│   ├── app.py            # Tier 2: Flask routes, JSON, serves the frontend
│   ├── services.py       # Tier 2: validation, business rules, transactions
│   ├── db.py             # Tier 3: schema, connections, seed data
│   └── tests/
│       └── test_api.py   # Integration tests against a temp database
├── frontend/             # Tier 1: browser UI
│   ├── index.html
│   ├── styles.css
│   └── app.js
└── data/                 # Created at runtime (SQLite file)
```

## Design notes and simplifications

- **Hotel rooms** are a single pool per hotel, not tracked per date. Two overlapping stays can't both be booked beyond the room count, even on different dates. A production system would track availability per night.
- **Authentication** is not included. "My bookings" uses the email address as a lightweight lookup key. A real app would add user accounts and password or token auth.
- **Payments** are not included. A booking is confirmed as soon as it is saved.
- **Pricing** is a flat per-seat or per-night rate. It has no taxes, fees or surge pricing.
- **Concurrency:** seat and room decrements use a conditional `UPDATE ... WHERE stock >= n`, so two users can't oversell the last seat.
