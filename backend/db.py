"""Data tier: SQLite connection handling, schema and seed data.

Only this module knows about SQL schema and connections. The logic tier
(services.py) talks to it through connect() and transaction().
"""
import datetime as dt
import os
import sqlite3
from contextlib import contextmanager

DEFAULT_DB = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data", "travel.db")
DATETIME_FMT = "%Y-%m-%d %H:%M"

SCHEMA = """
CREATE TABLE IF NOT EXISTS flights (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    airline         TEXT    NOT NULL,
    flight_number   TEXT    NOT NULL,
    origin          TEXT    NOT NULL,
    destination     TEXT    NOT NULL,
    departure       TEXT    NOT NULL,
    arrival         TEXT    NOT NULL,
    price           REAL    NOT NULL CHECK (price >= 0),
    seats_available INTEGER NOT NULL CHECK (seats_available >= 0)
);

CREATE TABLE IF NOT EXISTS hotels (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    name             TEXT    NOT NULL,
    city             TEXT    NOT NULL,
    country          TEXT    NOT NULL,
    stars            INTEGER NOT NULL CHECK (stars BETWEEN 1 AND 5),
    price_per_night  REAL    NOT NULL CHECK (price_per_night >= 0),
    rooms_available  INTEGER NOT NULL CHECK (rooms_available >= 0),
    description      TEXT    NOT NULL DEFAULT '',
    amenities        TEXT    NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS bookings (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    reference      TEXT    NOT NULL UNIQUE,
    kind           TEXT    NOT NULL CHECK (kind IN ('flight', 'hotel')),
    flight_id      INTEGER REFERENCES flights(id),
    hotel_id       INTEGER REFERENCES hotels(id),
    customer_name  TEXT    NOT NULL,
    customer_email TEXT    NOT NULL,
    quantity       INTEGER NOT NULL CHECK (quantity > 0),
    start_date     TEXT    NOT NULL,
    end_date       TEXT    NOT NULL,
    total_price    REAL    NOT NULL,
    status         TEXT    NOT NULL DEFAULT 'confirmed' CHECK (status IN ('confirmed', 'cancelled')),
    created_at     TEXT    NOT NULL DEFAULT (datetime('now')),
    CHECK ((kind = 'flight' AND flight_id IS NOT NULL AND hotel_id IS NULL)
        OR (kind = 'hotel'  AND hotel_id IS NOT NULL AND flight_id IS NULL))
);

CREATE INDEX IF NOT EXISTS idx_bookings_email ON bookings(customer_email);
"""

# (name, city, country, stars, price per night in INR, rooms, description, amenities)
HOTEL_SEED = [
    ("Lotus Bay Resort", "Goa", "India", 5, 9200, 12,
     "Beachfront resort with an infinity pool and sunset bar.", "Pool,Spa,Beach access,Breakfast"),
    ("Marina Heights Hotel", "Mumbai", "India", 4, 6400, 20,
     "Sea-facing rooms on Marine Drive.", "Wi-Fi,Gym,Breakfast,Airport shuttle"),
    ("Old Fort Boutique", "Delhi", "India", 3, 3100, 15,
     "Heritage haveli with courtyard dining.", "Wi-Fi,Restaurant,Parking"),
    ("Garden City Inn", "Bengaluru", "India", 4, 5200, 25,
     "Quiet business hotel near the tech corridor.", "Wi-Fi,Gym,Meeting rooms"),
    ("Palm Crest Tower", "Dubai", "UAE", 5, 17800, 18,
     "Skyline views and a rooftop pool.", "Pool,Spa,Gym,Airport shuttle"),
    ("Harbour Lane Hostel", "Singapore", "Singapore", 2, 2600, 30,
     "Budget pods and a shared lounge.", "Wi-Fi,Lounge,Laundry"),
    ("Thames Riverside Hotel", "London", "UK", 4, 15400, 14,
     "Riverside rooms a short walk from the London Eye.", "Wi-Fi,Restaurant,Bar"),
    ("Silk Road Suites", "Bangkok", "Thailand", 4, 6900, 16,
     "Spacious suites with a rooftop bar.", "Pool,Spa,Wi-Fi"),
    ("Summit View Lodge", "Shimla", "India", 3, 2800, 10,
     "Hillside cottages with mountain views.", "Fireplace,Parking,Breakfast"),
    ("Coral Reef Inn", "Kochi", "India", 3, 2400, 12,
     "A short walk to the Fort Kochi waterfront.", "Wi-Fi,Breakfast,Bicycles"),
]

# (airline, flight number, origin, destination, dep hour, dep minute, duration hours, price per seat, seats)
ROUTE_SEED = [
    ("Cloudline Air", "CL-101", "DEL", "BOM", 6, 30, 2.25, 4200, 180),
    ("Meridian Airways", "MA-212", "BOM", "BLR", 9, 15, 1.75, 3900, 160),
    ("Skyhop", "SH-340", "BLR", "GOI", 14, 0, 1.5, 3100, 150),
    ("Aurora Airlines", "AU-455", "DEL", "DXB", 2, 45, 3.5, 18500, 220),
    ("Zenith Air", "ZA-623", "BLR", "SIN", 23, 10, 4.5, 21400, 240),
    ("Horizon Jet", "HJ-778", "BOM", "LHR", 20, 40, 9.25, 52000, 300),
    ("Cloudline Air", "CL-890", "DEL", "BKK", 8, 20, 4.0, 16800, 200),
    ("Meridian Airways", "MA-918", "BOM", "DOH", 1, 30, 3.0, 14900, 190),
]
# Days from today on which each route departs.
FLIGHT_DAY_OFFSETS = (2, 9, 16, 30)


def db_path():
    return os.environ.get("TRAVEL_DB", DEFAULT_DB)


def connect():
    path = os.path.abspath(db_path())
    os.makedirs(os.path.dirname(path), exist_ok=True)
    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def transaction():
    """Yield a connection; commit on success, roll back on any exception."""
    conn = connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def _seed(conn):
    conn.executemany(
        "INSERT INTO hotels (name, city, country, stars, price_per_night, rooms_available, description, amenities) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        HOTEL_SEED,
    )
    today = dt.date.today()
    rows = []
    for offset in FLIGHT_DAY_OFFSETS:
        day = today + dt.timedelta(days=offset)
        for airline, number, origin, dest, hour, minute, hours, price, seats in ROUTE_SEED:
            dep = dt.datetime.combine(day, dt.time(hour, minute))
            arr = dep + dt.timedelta(hours=hours)
            rows.append((airline, number, origin, dest, dep.strftime(DATETIME_FMT),
                         arr.strftime(DATETIME_FMT), price, seats))
    conn.executemany(
        "INSERT INTO flights (airline, flight_number, origin, destination, departure, arrival, price, seats_available) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        rows,
    )


def init_db():
    """Create tables and seed sample inventory if the database is empty."""
    with transaction() as conn:
        conn.executescript(SCHEMA)
        if conn.execute("SELECT COUNT(*) FROM hotels").fetchone()[0] == 0:
            _seed(conn)
