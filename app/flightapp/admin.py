"""Administrator pages (role ADMIN only).

* Dashboard with statistics (GROUP BY queries)
* Flights      : list, insert, update, delete, passenger list
* Airports, airlines, aircraft : list, insert, update, delete
* Bookings     : list, cancel
* Users        : list
"""
import psycopg2
from flask import (Blueprint, abort, flash, redirect, render_template, request,
                   session, url_for)

from .auth import role_required
from .db import error_message, execute, query, transaction

bp = Blueprint("admin", __name__, url_prefix="/admin")

FLIGHT_STATUSES = ("SCHEDULED", "DELAYED", "CANCELLED", "DEPARTED", "ARRIVED")


@bp.before_request
@role_required("ADMIN")
def only_admins():
    """Every URL that starts with /admin requires the ADMIN role."""
    return None


# ----------------------------------------------------------------------
# Dashboard
# ----------------------------------------------------------------------
@bp.route("/")
def dashboard():
    stats = query(
        "SELECT (SELECT COUNT(*) FROM flight WHERE departure_time > LOCALTIMESTAMP "
        "          AND status <> 'CANCELLED')                                   AS upcoming_flights, "
        "       (SELECT COUNT(*) FROM booking WHERE status = 'CONFIRMED')       AS confirmed_bookings, "
        "       (SELECT COUNT(*) FROM customer)                                 AS customers, "
        "       (SELECT COUNT(*) FROM ticket t JOIN booking b ON b.booking_id = t.booking_id "
        "         WHERE b.status = 'CONFIRMED')                                 AS tickets_sold, "
        "       (SELECT COALESCE(SUM(t.price), 0) FROM ticket t JOIN booking b ON b.booking_id = t.booking_id "
        "         WHERE b.status = 'CONFIRMED')                                 AS revenue", one=True)
    revenue_by_airline = query(
        "SELECT al.airline_name, COUNT(t.ticket_id) AS tickets_sold, SUM(t.price) AS total_revenue "
        "FROM ticket t "
        "JOIN booking  b  ON b.booking_id    = t.booking_id "
        "JOIN flight   f  ON f.flight_id     = t.flight_id "
        "JOIN aircraft ac ON ac.aircraft_id  = f.aircraft_id "
        "JOIN airline  al ON al.airline_code = ac.airline_code "
        "WHERE b.status = 'CONFIRMED' "
        "GROUP BY al.airline_name "
        "ORDER BY total_revenue DESC")
    occupancy = query(
        "SELECT flight_id, flight_no, origin_code, destination_code, departure_time, status, "
        "       business_seats + economy_seats AS capacity, business_sold + economy_sold AS sold "
        "FROM flight_overview WHERE departure_time > LOCALTIMESTAMP "
        "ORDER BY departure_time LIMIT 8")
    recent = query(
        "SELECT b.booking_id, b.booking_ref, b.booking_date, b.status, u.first_name || ' ' || u.last_name AS customer, "
        "       (SELECT COALESCE(SUM(price), 0) FROM ticket WHERE booking_id = b.booking_id) AS total_amount "
        "FROM booking b JOIN app_user u ON u.user_id = b.customer_id "
        "ORDER BY b.booking_date DESC LIMIT 5")
    return render_template("admin/dashboard.html", stats=stats, revenue_by_airline=revenue_by_airline,
                           occupancy=occupancy, recent=recent)


# ----------------------------------------------------------------------
# Flights
# ----------------------------------------------------------------------
FLIGHT_MESSAGES = {
    "chk_flight_route": "Origin and destination must be different airports.",
    "chk_flight_times": "The arrival time must be later than the departure time.",
    "chk_flight_prices": "The economy price must be positive and the business price "
                         "cannot be lower than the economy price.",
    "uq_flight_departure": "This flight number already has a flight at the same departure time.",
    "fk_ticket_flight": "This flight already has tickets, so it cannot be deleted. "
                        "Change its status to CANCELLED instead.",
}


def flight_form_values(form):
    """Values in the same order as the %s placeholders of INSERT/UPDATE flight."""
    return (form.get("flight_no", "").strip().upper(),
            form.get("origin_code"), form.get("destination_code"),
            form.get("departure_time"), form.get("arrival_time"),
            form.get("economy_price") or None, form.get("business_price") or None,
            form.get("status"), form.get("aircraft_id") or None,
            session["user_id"])


def flight_form(flight, title, status=200):
    airports = query("SELECT airport_code, city FROM airport ORDER BY city, airport_code")
    aircraft = query("SELECT ac.aircraft_id, ac.registration_no, ac.model, al.airline_name "
                     "FROM aircraft ac JOIN airline al ON al.airline_code = ac.airline_code "
                     "ORDER BY al.airline_name, ac.registration_no")
    return render_template("admin/flight_form.html", flight=flight, title=title, airports=airports,
                           aircraft=aircraft, statuses=FLIGHT_STATUSES), status


@bp.route("/flights")
def flights():
    rows = query("SELECT fo.*, u.first_name || ' ' || u.last_name AS manager "
                 "FROM flight_overview fo "
                 "JOIN flight f ON f.flight_id = fo.flight_id "
                 "LEFT JOIN app_user u ON u.user_id = f.managed_by "
                 "ORDER BY fo.departure_time")
    return render_template("admin/flights.html", flights=rows)


@bp.route("/flights/new", methods=["GET", "POST"])
def flight_new():
    if request.method == "POST":
        try:
            execute("INSERT INTO flight (flight_no, origin_code, destination_code, departure_time, "
                    "arrival_time, economy_price, business_price, status, aircraft_id, managed_by) "
                    "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)", flight_form_values(request.form))
        except psycopg2.Error as exc:
            flash(error_message(exc, FLIGHT_MESSAGES), "error")
            return flight_form(request.form, "Add flight", 400)
        flash("The flight has been added.", "success")
        return redirect(url_for("admin.flights"))
    return flight_form({"status": "SCHEDULED"}, "Add flight")


@bp.route("/flights/<int:flight_id>/edit", methods=["GET", "POST"])
def flight_edit(flight_id):
    flight = query("SELECT * FROM flight WHERE flight_id = %s", (flight_id,), one=True)
    if flight is None:
        abort(404, description="Flight not found.")
    if request.method == "POST":
        try:
            execute("UPDATE flight SET flight_no = %s, origin_code = %s, destination_code = %s, "
                    "departure_time = %s, arrival_time = %s, economy_price = %s, business_price = %s, "
                    "status = %s, aircraft_id = %s, managed_by = %s WHERE flight_id = %s",
                    flight_form_values(request.form) + (flight_id,))
        except psycopg2.Error as exc:
            flash(error_message(exc, FLIGHT_MESSAGES), "error")
            return flight_form(dict(request.form, flight_id=flight_id), "Edit flight", 400)
        flash(f"Flight {request.form.get('flight_no', '').upper()} has been updated.", "success")
        return redirect(url_for("admin.flights"))
    return flight_form(flight, "Edit flight")


@bp.route("/flights/<int:flight_id>/delete", methods=["POST"])
def flight_delete(flight_id):
    try:
        deleted = execute("DELETE FROM flight WHERE flight_id = %s", (flight_id,))
        flash("The flight has been deleted." if deleted else "Flight not found.",
              "success" if deleted else "error")
    except psycopg2.Error as exc:
        flash(error_message(exc, FLIGHT_MESSAGES), "error")
    return redirect(url_for("admin.flights"))


@bp.route("/flights/<int:flight_id>/passengers")
def flight_passengers(flight_id):
    flight = query("SELECT * FROM flight_overview WHERE flight_id = %s", (flight_id,), one=True)
    if flight is None:
        abort(404, description="Flight not found.")
    passengers = query(
        "SELECT t.seat_no, t.cabin_class, t.price, p.first_name, p.last_name, p.passport_no, "
        "       p.nationality, p.gender, b.booking_ref, u.username "
        "FROM ticket t "
        "JOIN booking   b ON b.booking_id   = t.booking_id "
        "JOIN passenger p ON p.passenger_id = t.passenger_id "
        "JOIN app_user  u ON u.user_id      = b.customer_id "
        "WHERE t.flight_id = %s AND b.status = 'CONFIRMED' "
        "ORDER BY substring(t.seat_no FROM '^[0-9]+')::INTEGER, t.seat_no", (flight_id,))
    return render_template("admin/manifest.html", flight=flight, passengers=passengers)


# ----------------------------------------------------------------------
# Airports, airlines and aircraft: the same four pages for each table.
# The SQL of every operation is written out explicitly below.
# ----------------------------------------------------------------------
RESOURCES = {
    "airports": {
        "title": "Airports", "item": "airport", "key": "airport_code",
        "list_sql": "SELECT a.*, (SELECT COUNT(*) FROM flight f WHERE f.origin_code = a.airport_code "
                    "OR f.destination_code = a.airport_code) AS flights FROM airport a ORDER BY a.airport_code",
        "get_sql": "SELECT * FROM airport WHERE airport_code = %s",
        "insert_sql": "INSERT INTO airport (airport_code, airport_name, city, country) VALUES (%s, %s, %s, %s)",
        "update_sql": "UPDATE airport SET airport_code = %s, airport_name = %s, city = %s, country = %s "
                      "WHERE airport_code = %s",
        "delete_sql": "DELETE FROM airport WHERE airport_code = %s",
        "columns": [("airport_code", "Code"), ("airport_name", "Airport"), ("city", "City"),
                    ("country", "Country"), ("flights", "Flights")],
        "fields": [
            {"name": "airport_code", "label": "IATA code (3 letters)", "maxlength": 3, "pattern": "[A-Za-z]{3}", "upper": True},
            {"name": "airport_name", "label": "Airport name", "maxlength": 80},
            {"name": "city", "label": "City", "maxlength": 40},
            {"name": "country", "label": "Country", "maxlength": 40},
        ],
        "messages": {"pk_airport": "An airport with this code already exists.",
                     "fk_flight_origin": "This airport is used by flights, so it cannot be deleted.",
                     "fk_flight_destination": "This airport is used by flights, so it cannot be deleted."},
    },
    "airlines": {
        "title": "Airlines", "item": "airline", "key": "airline_code",
        "list_sql": "SELECT al.*, (SELECT COUNT(*) FROM aircraft ac WHERE ac.airline_code = al.airline_code) "
                    "AS aircraft FROM airline al ORDER BY al.airline_name",
        "get_sql": "SELECT * FROM airline WHERE airline_code = %s",
        "insert_sql": "INSERT INTO airline (airline_code, airline_name, country) VALUES (%s, %s, %s)",
        "update_sql": "UPDATE airline SET airline_code = %s, airline_name = %s, country = %s WHERE airline_code = %s",
        "delete_sql": "DELETE FROM airline WHERE airline_code = %s",
        "columns": [("airline_code", "Code"), ("airline_name", "Airline"), ("country", "Country"),
                    ("aircraft", "Aircraft")],
        "fields": [
            {"name": "airline_code", "label": "IATA code (2 characters)", "maxlength": 2, "pattern": "[A-Za-z0-9]{2}", "upper": True},
            {"name": "airline_name", "label": "Airline name", "maxlength": 60},
            {"name": "country", "label": "Country", "maxlength": 40},
        ],
        "messages": {"pk_airline": "An airline with this code already exists.",
                     "uq_airline_name": "An airline with this name already exists.",
                     "fk_aircraft_airline": "This airline still owns aircraft, so it cannot be deleted."},
    },
    "aircraft": {
        "title": "Aircraft", "item": "aircraft", "key": "aircraft_id",
        "list_sql": "SELECT ac.*, al.airline_name, ac.business_seats + ac.economy_seats AS capacity "
                    "FROM aircraft ac JOIN airline al ON al.airline_code = ac.airline_code "
                    "ORDER BY al.airline_name, ac.registration_no",
        "get_sql": "SELECT * FROM aircraft WHERE aircraft_id = %s",
        "insert_sql": "INSERT INTO aircraft (registration_no, model, business_seats, economy_seats, airline_code) "
                      "VALUES (%s, %s, %s, %s, %s)",
        "update_sql": "UPDATE aircraft SET registration_no = %s, model = %s, business_seats = %s, "
                      "economy_seats = %s, airline_code = %s WHERE aircraft_id = %s",
        "delete_sql": "DELETE FROM aircraft WHERE aircraft_id = %s",
        "columns": [("registration_no", "Registration"), ("model", "Model"), ("airline_name", "Airline"),
                    ("business_seats", "Business"), ("economy_seats", "Economy"), ("capacity", "Capacity")],
        "fields": [
            {"name": "registration_no", "label": "Registration (tail number)", "maxlength": 10, "upper": True},
            {"name": "model", "label": "Model", "maxlength": 40},
            {"name": "business_seats", "label": "Business seats (0-60)", "type": "number", "min": 0, "max": 60},
            {"name": "economy_seats", "label": "Economy seats (1-500)", "type": "number", "min": 1, "max": 500},
            {"name": "airline_code", "label": "Airline", "type": "select",
             "options_sql": "SELECT airline_code AS value, airline_name AS label FROM airline ORDER BY airline_name"},
        ],
        "messages": {"uq_aircraft_registration": "An aircraft with this registration already exists.",
                     "chk_aircraft_seats": "Business seats must be 0-60 and economy seats 1-500.",
                     "fk_flight_aircraft": "This aircraft is used by flights, so it cannot be deleted."},
    },
}


def get_resource(name):
    res = RESOURCES.get(name)
    if res is None:
        abort(404)
    return res


def resource_values(res, form):
    values = []
    for field in res["fields"]:
        value = form.get(field["name"], "").strip()
        if field.get("upper"):
            value = value.upper()
        values.append(value or None)
    return tuple(values)


def resource_form(res, record, is_new, status=200):
    options = {f["name"]: query(f["options_sql"]) for f in res["fields"] if f.get("type") == "select"}
    return render_template("admin/form.html", res=res, record=record, is_new=is_new, options=options), status


@bp.route("/<resource>")
def resource_list(resource):
    res = get_resource(resource)
    return render_template("admin/list.html", res=res, resource=resource, rows=query(res["list_sql"]))


@bp.route("/<resource>/new", methods=["GET", "POST"])
def resource_new(resource):
    res = get_resource(resource)
    if request.method == "POST":
        try:
            execute(res["insert_sql"], resource_values(res, request.form))
        except psycopg2.Error as exc:
            flash(error_message(exc, res["messages"]), "error")
            return resource_form(res, request.form, True, 400)
        flash(f"The {res['item']} has been added.", "success")
        return redirect(url_for("admin.resource_list", resource=resource))
    return resource_form(res, {}, True)


def get_record(res, key):
    try:
        record = query(res["get_sql"], (key,), one=True)
    except psycopg2.DataError:          # e.g. a non-numeric aircraft id in the URL
        record = None
    if record is None:
        abort(404, description="Record not found.")
    return record


@bp.route("/<resource>/<key>/edit", methods=["GET", "POST"])
def resource_edit(resource, key):
    res = get_resource(resource)
    record = get_record(res, key)
    if request.method == "POST":
        try:
            execute(res["update_sql"], resource_values(res, request.form) + (key,))
        except psycopg2.Error as exc:
            flash(error_message(exc, res["messages"]), "error")
            return resource_form(res, request.form, False, 400)
        flash(f"The {res['item']} has been updated.", "success")
        return redirect(url_for("admin.resource_list", resource=resource))
    return resource_form(res, record, False)


@bp.route("/<resource>/<key>/delete", methods=["POST"])
def resource_delete(resource, key):
    res = get_resource(resource)
    get_record(res, key)
    try:
        deleted = execute(res["delete_sql"], (key,))
        flash(f"The {res['item']} has been deleted." if deleted else "Record not found.",
              "success" if deleted else "error")
    except psycopg2.Error as exc:
        flash(error_message(exc, res["messages"]), "error")
    return redirect(url_for("admin.resource_list", resource=resource))


# ----------------------------------------------------------------------
# Bookings and users
# ----------------------------------------------------------------------
@bp.route("/bookings")
def bookings():
    rows = query(
        "SELECT b.booking_id, b.booking_ref, b.booking_date, b.status, b.payment_method, "
        "       u.username, u.first_name || ' ' || u.last_name AS customer, "
        "       COUNT(t.ticket_id) AS tickets, COALESCE(SUM(t.price), 0) AS total_amount, "
        "       STRING_AGG(DISTINCT f.flight_no, ', ') AS flights "
        "FROM booking b "
        "JOIN app_user u     ON u.user_id   = b.customer_id "
        "LEFT JOIN ticket t  ON t.booking_id = b.booking_id "
        "LEFT JOIN flight f  ON f.flight_id  = t.flight_id "
        "GROUP BY b.booking_id, u.username, u.first_name, u.last_name "
        "ORDER BY b.booking_date DESC")
    return render_template("admin/bookings.html", bookings=rows)


@bp.route("/bookings/<int:booking_id>/cancel", methods=["POST"])
def booking_cancel(booking_id):
    booking = query("SELECT b.booking_ref, b.customer_id, "
                    "       (SELECT COALESCE(SUM(price), 0) FROM ticket WHERE booking_id = b.booking_id) AS total "
                    "FROM booking b WHERE b.booking_id = %s AND b.status = 'CONFIRMED'", (booking_id,), one=True)
    if booking is None:
        flash("Only confirmed bookings can be cancelled.", "error")
        return redirect(url_for("admin.bookings"))
    with transaction() as cur:
        cur.execute("UPDATE booking SET status = 'CANCELLED' WHERE booking_id = %s", (booking_id,))
        cur.execute("UPDATE ticket SET seat_no = NULL WHERE booking_id = %s", (booking_id,))
        cur.execute("UPDATE customer SET loyalty_points = GREATEST(loyalty_points - %s, 0) WHERE user_id = %s",
                    (int(booking["total"] // 10), booking["customer_id"]))
    flash(f"Booking {booking['booking_ref']} has been cancelled.", "success")
    return redirect(url_for("admin.bookings"))


@bp.route("/users")
def users():
    rows = query(
        "SELECT u.user_id, u.username, u.first_name, u.last_name, u.email, u.role, u.created_at, "
        "       a.staff_no, a.job_title, c.phone, c.loyalty_points, "
        "       (SELECT COUNT(*) FROM booking b WHERE b.customer_id = u.user_id) AS bookings "
        "FROM app_user u "
        "LEFT JOIN admin a    ON a.user_id = u.user_id "
        "LEFT JOIN customer c ON c.user_id = u.user_id "
        "ORDER BY u.role, u.user_id")
    return render_template("admin/users.html", users=rows)
