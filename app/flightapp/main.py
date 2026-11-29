"""Public pages: home page, flight search and flight details."""
from datetime import date

from flask import Blueprint, abort, render_template, request

from .db import query
from .seats import seat_map

bp = Blueprint("main", __name__)

BOOKABLE_STATUSES = ("SCHEDULED", "DELAYED")


def all_airports():
    return query("SELECT airport_code, airport_name, city FROM airport ORDER BY city, airport_code")


def taken_seats(flight_id):
    """Seats that belong to confirmed bookings on this flight."""
    rows = query("SELECT t.seat_no FROM ticket t "
                 "JOIN booking b ON b.booking_id = t.booking_id "
                 "WHERE t.flight_id = %s AND b.status = 'CONFIRMED' AND t.seat_no IS NOT NULL",
                 (flight_id,))
    return {r["seat_no"] for r in rows}


def get_flight(flight_id):
    flight = query("SELECT *, departure_time > LOCALTIMESTAMP AS is_upcoming "
                   "FROM flight_overview WHERE flight_id = %s", (flight_id,), one=True)
    if flight is None:
        abort(404, description="Flight not found.")
    return flight


def is_bookable(flight):
    """A flight can be booked if it has not departed and is not cancelled."""
    return flight["is_upcoming"] and flight["status"] in BOOKABLE_STATUSES


def read_search_args(args):
    """Read and validate the search form (origin, destination, date, passengers, cabin)."""
    try:
        pax = min(max(int(args.get("pax", 1)), 1), 4)
    except ValueError:
        pax = 1
    cabin = args.get("cabin", "ECONOMY")
    if cabin not in ("ECONOMY", "BUSINESS"):
        cabin = "ECONOMY"
    travel_date = args.get("date", "")
    try:
        travel_date = date.fromisoformat(travel_date).isoformat() if travel_date else ""
    except ValueError:
        travel_date = ""
    return {
        "origin": args.get("origin", "").upper()[:3],
        "destination": args.get("destination", "").upper()[:3],
        "date": travel_date,
        "pax": pax,
        "cabin": cabin,
    }


@bp.route("/")
def index():
    upcoming = query("SELECT * FROM flight_overview "
                     "WHERE departure_time > LOCALTIMESTAMP AND status IN %s "
                     "ORDER BY departure_time LIMIT 8", (BOOKABLE_STATUSES,))
    return render_template("index.html", airports=all_airports(), flights=upcoming,
                           search=read_search_args({}))


@bp.route("/flights")
def search():
    s = read_search_args(request.args)
    sql = ("SELECT * FROM flight_overview "
           "WHERE departure_time > LOCALTIMESTAMP AND status IN %s")
    params = [BOOKABLE_STATUSES]
    if s["origin"]:
        sql += " AND origin_code = %s"
        params.append(s["origin"])
    if s["destination"]:
        sql += " AND destination_code = %s"
        params.append(s["destination"])
    if s["date"]:
        sql += " AND departure_time::date = %s"
        params.append(s["date"])
    sql += " ORDER BY departure_time"
    flights = query(sql, tuple(params))
    return render_template("flights.html", flights=flights, airports=all_airports(), search=s)


@bp.route("/flights/<int:flight_id>")
def flight_detail(flight_id):
    flight = get_flight(flight_id)
    s = read_search_args(request.args)
    taken = taken_seats(flight_id)
    return render_template("flight_detail.html", flight=flight, search=s,
                           seat_columns=seat_map(flight["business_seats"], flight["economy_seats"], taken),
                           bookable=is_bookable(flight), interactive=False)
