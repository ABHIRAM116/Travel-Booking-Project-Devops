"""Logic tier: validation, business rules and transactions.

No HTTP or SQL-shaped details leak out of here: routes (app.py) call these
functions and get plain dicts back, or an AppError subclass with a status code.
"""
import datetime as dt
import re
import secrets

from db import DATETIME_FMT, connect, transaction

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
MAX_NIGHTS = 30
MAX_PASSENGERS = 9
MAX_ROOMS = 5

# Whitelists for ORDER BY so user input never reaches the SQL text directly.
FLIGHT_SORTS = {"departure": "departure ASC", "price": "price ASC, departure ASC"}
HOTEL_SORTS = {
    "price": "price_per_night ASC",
    "stars": "stars DESC, price_per_night ASC",
    "name": "name ASC",
}

_BOOKING_SQL = """
SELECT b.*, f.airline, f.flight_number, f.origin, f.destination, f.departure, f.arrival,
       h.name AS hotel_name, h.city AS hotel_city, h.stars AS hotel_stars
FROM bookings b
LEFT JOIN flights f ON f.id = b.flight_id
LEFT JOIN hotels  h ON h.id = b.hotel_id
"""


class AppError(Exception):
    status = 400


class NotFound(AppError):
    status = 404


class Conflict(AppError):
    status = 409


# ---------- helpers ----------

def _query(sql, params=()):
    conn = connect()
    try:
        return [dict(row) for row in conn.execute(sql, params).fetchall()]
    finally:
        conn.close()


def _parse_date(value, field):
    try:
        return dt.date.fromisoformat(str(value))
    except (TypeError, ValueError):
        raise AppError(f"{field} must be a valid date (YYYY-MM-DD)")


def _parse_int(value, field, low, high):
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise AppError(f"{field} must be a whole number")
    if not low <= number <= high:
        raise AppError(f"{field} must be between {low} and {high}")
    return number


def _parse_number(value, field):
    try:
        number = float(value)
    except (TypeError, ValueError):
        raise AppError(f"{field} must be a number")
    if number < 0:
        raise AppError(f"{field} cannot be negative")
    return number


def _clean_email(value):
    email = str(value or "").strip().lower()
    if not EMAIL_RE.match(email):
        raise AppError("Please enter a valid email address")
    return email


def _now_str():
    return dt.datetime.now().strftime(DATETIME_FMT)


def _fetch_booking(conn, reference):
    row = conn.execute(_BOOKING_SQL + " WHERE b.reference = ?", (reference,)).fetchone()
    return dict(row) if row else None


# ---------- catalogue ----------

def list_destinations():
    airports = _query(
        "SELECT origin AS code FROM flights UNION SELECT destination FROM flights ORDER BY code"
    )
    cities = _query("SELECT DISTINCT city FROM hotels ORDER BY city")
    return {
        "airports": [r["code"] for r in airports],
        "cities": [r["city"] for r in cities],
    }


def search_flights(origin="", destination="", date="", max_price="", sort="departure"):
    clauses, params = ["seats_available > 0", "departure >= ?"], [_now_str()]
    if origin:
        clauses.append("UPPER(origin) = ?")
        params.append(origin.strip().upper())
    if destination:
        clauses.append("UPPER(destination) = ?")
        params.append(destination.strip().upper())
    if date:
        clauses.append("substr(departure, 1, 10) = ?")
        params.append(_parse_date(date, "Date").isoformat())
    if max_price:
        clauses.append("price <= ?")
        params.append(_parse_number(max_price, "Max price"))
    order = FLIGHT_SORTS.get(sort, FLIGHT_SORTS["departure"])
    sql = f"SELECT * FROM flights WHERE {' AND '.join(clauses)} ORDER BY {order} LIMIT 100"
    return _query(sql, params)


def search_hotels(city="", min_stars="", max_price="", sort="price"):
    clauses, params = ["rooms_available > 0"], []
    if city:
        clauses.append("LOWER(city) LIKE ?")
        params.append(f"%{city.strip().lower()}%")
    if min_stars:
        clauses.append("stars >= ?")
        params.append(_parse_int(min_stars, "Minimum stars", 1, 5))
    if max_price:
        clauses.append("price_per_night <= ?")
        params.append(_parse_number(max_price, "Max price"))
    order = HOTEL_SORTS.get(sort, HOTEL_SORTS["price"])
    sql = f"SELECT * FROM hotels WHERE {' AND '.join(clauses)} ORDER BY {order} LIMIT 100"
    return _query(sql, params)


def get_hotel(hotel_id):
    rows = _query("SELECT * FROM hotels WHERE id = ?", (hotel_id,))
    if not rows:
        raise NotFound("Hotel not found")
    return rows[0]


# ---------- bookings ----------

def create_booking(payload):
    kind = str(payload.get("kind", "")).strip().lower()
    name = str(payload.get("customer_name", "")).strip()
    if not 2 <= len(name) <= 80:
        raise AppError("Name must be between 2 and 80 characters")
    email = _clean_email(payload.get("customer_email"))
    item_id = _parse_int(payload.get("item_id"), "item_id", 1, 2**31 - 1)
    today = dt.date.today()

    with transaction() as conn:
        if kind == "flight":
            quantity = _parse_int(payload.get("quantity", 1), "Passengers", 1, MAX_PASSENGERS)
            flight = conn.execute("SELECT * FROM flights WHERE id = ?", (item_id,)).fetchone()
            if flight is None:
                raise NotFound("Flight not found")
            if flight["departure"] < _now_str():
                raise Conflict("This flight has already departed")
            # Conditional UPDATE is atomic: it only succeeds if enough seats remain.
            cur = conn.execute(
                "UPDATE flights SET seats_available = seats_available - ? "
                "WHERE id = ? AND seats_available >= ?",
                (quantity, item_id, quantity),
            )
            if cur.rowcount == 0:
                raise Conflict(f"Not enough seats left on this flight for {quantity} passenger(s)")
            total = round(flight["price"] * quantity, 2)
            start, end = flight["departure"][:10], flight["arrival"][:10]
            flight_id, hotel_id = item_id, None

        elif kind == "hotel":
            quantity = _parse_int(payload.get("quantity", 1), "Rooms", 1, MAX_ROOMS)
            check_in = _parse_date(payload.get("start_date"), "Check-in date")
            check_out = _parse_date(payload.get("end_date"), "Check-out date")
            if check_in < today:
                raise AppError("Check-in cannot be in the past")
            nights = (check_out - check_in).days
            if nights < 1:
                raise AppError("Check-out must be after check-in")
            if nights > MAX_NIGHTS:
                raise AppError(f"Stays are limited to {MAX_NIGHTS} nights")
            hotel = conn.execute("SELECT * FROM hotels WHERE id = ?", (item_id,)).fetchone()
            if hotel is None:
                raise NotFound("Hotel not found")
            cur = conn.execute(
                "UPDATE hotels SET rooms_available = rooms_available - ? "
                "WHERE id = ? AND rooms_available >= ?",
                (quantity, item_id, quantity),
            )
            if cur.rowcount == 0:
                raise Conflict(f"Not enough rooms left at this hotel for {quantity} room(s)")
            total = round(hotel["price_per_night"] * nights * quantity, 2)
            start, end = check_in.isoformat(), check_out.isoformat()
            flight_id, hotel_id = None, item_id

        else:
            raise AppError("kind must be 'flight' or 'hotel'")

        reference = "WL" + secrets.token_hex(3).upper()
        conn.execute(
            "INSERT INTO bookings (reference, kind, flight_id, hotel_id, customer_name, customer_email, "
            "quantity, start_date, end_date, total_price) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (reference, kind, flight_id, hotel_id, name, email, quantity, start, end, total),
        )
        return _fetch_booking(conn, reference)


def list_bookings(email):
    email = _clean_email(email)
    return _query(
        _BOOKING_SQL + " WHERE b.customer_email = ? ORDER BY b.created_at DESC, b.id DESC",
        (email,),
    )


def cancel_booking(reference, email):
    email = _clean_email(email)
    with transaction() as conn:
        booking = conn.execute(
            "SELECT * FROM bookings WHERE reference = ? AND customer_email = ?",
            (reference, email),
        ).fetchone()
        # Same message for "wrong email" and "no such booking": don't reveal which references exist.
        if booking is None:
            raise NotFound("No booking matches that reference and email")
        if booking["status"] == "cancelled":
            raise Conflict("This booking is already cancelled")
        if dt.date.fromisoformat(booking["start_date"]) < dt.date.today():
            raise Conflict("Trips that have already started cannot be cancelled")

        if booking["kind"] == "flight":
            conn.execute(
                "UPDATE flights SET seats_available = seats_available + ? WHERE id = ?",
                (booking["quantity"], booking["flight_id"]),
            )
        else:
            conn.execute(
                "UPDATE hotels SET rooms_available = rooms_available + ? WHERE id = ?",
                (booking["quantity"], booking["hotel_id"]),
            )
        conn.execute("UPDATE bookings SET status = 'cancelled' WHERE id = ?", (booking["id"],))
        return _fetch_booking(conn, reference)
