"""Customer pages: book a flight, list / cancel / delete bookings, edit profile."""
import secrets
from datetime import date

import psycopg2
from flask import (Blueprint, abort, flash, redirect, render_template, request,
                   session, url_for)
from werkzeug.security import check_password_hash

from .auth import EMAIL_RE, hash_password, login_required, role_required
from .db import error_message, execute, query, transaction
from .main import get_flight, is_bookable, read_search_args, taken_seats
from .seats import seat_map, seats_of_cabin

bp = Blueprint("customer", __name__)

PAYMENT_METHODS = ("CREDIT_CARD", "DEBIT_CARD", "BANK_TRANSFER")
REF_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"     # no I, O, 0, 1 (easy to read)
PASSENGER_FIELDS = ("first_name", "last_name", "passport_no", "nationality",
                    "birth_date", "gender", "seat_no")


class BookingError(Exception):
    """A business rule was violated while creating a booking."""


def new_booking_ref(cur):
    while True:
        ref = "".join(secrets.choice(REF_ALPHABET) for _ in range(6))
        cur.execute("SELECT 1 FROM booking WHERE booking_ref = %s", (ref,))
        if cur.fetchone() is None:
            return ref


def read_passengers(form, pax, free_seats):
    """Read the passenger blocks of the booking form and validate them."""
    passengers, errors, chosen = [], [], set()
    for i in range(pax):
        p = {f: form.get(f"{f}_{i}", "").strip() for f in PASSENGER_FIELDS}
        p["passport_no"] = p["passport_no"].upper()
        n = i + 1
        if not p["first_name"] or not p["last_name"]:
            errors.append(f"Passenger {n}: first and last name are required.")
        if not (5 <= len(p["passport_no"]) <= 20 and p["passport_no"].isalnum()):
            errors.append(f"Passenger {n}: passport / ID number must be 5-20 letters or digits.")
        if not p["nationality"]:
            errors.append(f"Passenger {n}: nationality is required.")
        try:
            born = date.fromisoformat(p["birth_date"])
            if not date(1900, 1, 1) <= born <= date.today():
                raise ValueError
        except ValueError:
            errors.append(f"Passenger {n}: please enter a valid birth date.")
        if p["gender"] not in ("F", "M", "X"):
            errors.append(f"Passenger {n}: please select a gender.")
        if p["seat_no"] not in free_seats:
            errors.append(f"Passenger {n}: please select an available seat.")
        elif p["seat_no"] in chosen:
            errors.append(f"Passenger {n}: seat {p['seat_no']} is already selected for another passenger.")
        chosen.add(p["seat_no"])
        passengers.append(p)
    return passengers, errors


# ----------------------------------------------------------------------
# Booking a flight  (INSERT into booking, passenger, ticket; UPDATE customer)
# ----------------------------------------------------------------------
@bp.route("/flights/<int:flight_id>/book", methods=["GET", "POST"])
@role_required("CUSTOMER")
def book(flight_id):
    flight = get_flight(flight_id)
    if not is_bookable(flight):
        flash("This flight can no longer be booked.", "error")
        return redirect(url_for("main.flight_detail", flight_id=flight_id))

    s = read_search_args(request.values)
    pax, cabin = s["pax"], s["cabin"]
    if cabin == "BUSINESS" and (not flight["business_seats"] or flight["business_price"] is None):
        flash("This flight has no business cabin, economy is selected instead.", "info")
        cabin = s["cabin"] = "ECONOMY"
    price = flight["business_price"] if cabin == "BUSINESS" else flight["economy_price"]

    taken = taken_seats(flight_id)
    free_seats = [x for x in seats_of_cabin(flight["business_seats"], flight["economy_seats"], cabin)
                  if x not in taken]
    if len(free_seats) < pax:
        flash(f"Only {len(free_seats)} {cabin.lower()} seat(s) are left on this flight.", "error")
        return redirect(url_for("main.flight_detail", flight_id=flight_id))

    def show_form(status=200):
        return render_template("book.html", flight=flight, search=s, pax=pax, cabin=cabin,
                               price=price, total=price * pax, free_seats=free_seats,
                               payment_methods=PAYMENT_METHODS, form=request.form, interactive=True,
                               seat_columns=seat_map(flight["business_seats"], flight["economy_seats"], taken)
                               ), status

    if request.method == "GET":
        return show_form()

    passengers, errors = read_passengers(request.form, pax, free_seats)
    payment_method = request.form.get("payment_method")
    if payment_method not in PAYMENT_METHODS:
        errors.append("Please select a payment method.")
    if errors:
        for e in errors:
            flash(e, "error")
        return show_form(400)

    try:
        with transaction() as cur:
            ref = new_booking_ref(cur)
            cur.execute("INSERT INTO booking (booking_ref, status, payment_method, customer_id) "
                        "VALUES (%s, 'CONFIRMED', %s, %s) RETURNING booking_id",
                        (ref, payment_method, session["user_id"]))
            booking_id = cur.fetchone()["booking_id"]

            for p in passengers:
                # Insert the passenger, or update his/her data if the passport number already exists
                cur.execute(
                    "INSERT INTO passenger (first_name, last_name, passport_no, nationality, birth_date, gender) "
                    "VALUES (%s, %s, %s, %s, %s, %s) "
                    "ON CONFLICT (passport_no) DO UPDATE SET first_name = EXCLUDED.first_name, "
                    "last_name = EXCLUDED.last_name, nationality = EXCLUDED.nationality, "
                    "birth_date = EXCLUDED.birth_date, gender = EXCLUDED.gender "
                    "RETURNING passenger_id",
                    (p["first_name"], p["last_name"], p["passport_no"], p["nationality"],
                     p["birth_date"], p["gender"]))
                passenger_id = cur.fetchone()["passenger_id"]

                cur.execute("SELECT 1 FROM ticket t JOIN booking b ON b.booking_id = t.booking_id "
                            "WHERE t.flight_id = %s AND t.passenger_id = %s AND b.status = 'CONFIRMED'",
                            (flight_id, passenger_id))
                if cur.fetchone():
                    raise BookingError(f"{p['first_name']} {p['last_name']} already has a ticket on this flight.")

                cur.execute("INSERT INTO ticket (booking_id, passenger_id, flight_id, cabin_class, seat_no, price) "
                            "VALUES (%s, %s, %s, %s, %s, %s)",
                            (booking_id, passenger_id, flight_id, cabin, p["seat_no"], price))

            # Loyalty programme: 1 point for every 10 TL
            cur.execute("UPDATE customer SET loyalty_points = loyalty_points + %s WHERE user_id = %s",
                        (int(price * pax // 10), session["user_id"]))
    except BookingError as exc:
        flash(str(exc), "error")
        return show_form(400)
    except psycopg2.Error as exc:
        flash(error_message(exc, {
            "uq_ticket_seat": "One of the selected seats has just been taken by another customer. "
                              "Please choose another seat.",
        }), "error")
        return redirect(url_for("customer.book", flight_id=flight_id, pax=pax, cabin=cabin))

    flash(f"Booking {ref} is confirmed. Have a nice flight!", "success")
    return redirect(url_for("customer.booking_detail", booking_id=booking_id))


# ----------------------------------------------------------------------
# My bookings
# ----------------------------------------------------------------------
def get_own_booking(booking_id):
    booking = query(
        "SELECT b.*, "
        "       (SELECT COALESCE(SUM(price), 0) FROM ticket WHERE booking_id = b.booking_id) AS total_amount, "
        "       NOT EXISTS (SELECT 1 FROM ticket t JOIN flight f ON f.flight_id = t.flight_id "
        "                   WHERE t.booking_id = b.booking_id "
        "                     AND f.departure_time <= LOCALTIMESTAMP) AS all_future "
        "FROM booking b WHERE b.booking_id = %s AND b.customer_id = %s",
        (booking_id, session["user_id"]), one=True)
    if booking is None:
        abort(404, description="Booking not found.")
    return booking


@bp.route("/my/bookings")
@role_required("CUSTOMER")
def my_bookings():
    bookings = query(
        "SELECT b.booking_id, b.booking_ref, b.booking_date, b.status, b.payment_method, "
        "       COUNT(t.ticket_id) AS tickets, COALESCE(SUM(t.price), 0) AS total_amount, "
        "       STRING_AGG(DISTINCT f.flight_no || ' ' || f.origin_code || '-' || f.destination_code, ', ') AS flights, "
        "       MIN(f.departure_time) AS first_departure "
        "FROM booking b "
        "LEFT JOIN ticket t ON t.booking_id = b.booking_id "
        "LEFT JOIN flight f ON f.flight_id = t.flight_id "
        "WHERE b.customer_id = %s "
        "GROUP BY b.booking_id "
        "ORDER BY b.booking_date DESC", (session["user_id"],))
    return render_template("my_bookings.html", bookings=bookings)


@bp.route("/my/bookings/<int:booking_id>")
@role_required("CUSTOMER")
def booking_detail(booking_id):
    booking = get_own_booking(booking_id)
    tickets = query(
        "SELECT t.ticket_id, t.cabin_class, t.seat_no, t.price, "
        "       p.first_name, p.last_name, p.passport_no, "
        "       f.flight_id, f.flight_no, f.departure_time, f.arrival_time, f.status AS flight_status, "
        "       f.origin_code, o.city AS origin_city, f.destination_code, d.city AS destination_city "
        "FROM ticket t "
        "JOIN passenger p ON p.passenger_id = t.passenger_id "
        "JOIN flight f    ON f.flight_id    = t.flight_id "
        "JOIN airport o   ON o.airport_code = f.origin_code "
        "JOIN airport d   ON d.airport_code = f.destination_code "
        "WHERE t.booking_id = %s "
        "ORDER BY f.departure_time, p.last_name, p.first_name", (booking_id,))
    return render_template("booking_detail.html", booking=booking, tickets=tickets)


@bp.route("/my/bookings/<int:booking_id>/cancel", methods=["POST"])
@role_required("CUSTOMER")
def cancel_booking(booking_id):
    """UPDATE: mark the booking as cancelled and release its seats."""
    booking = get_own_booking(booking_id)
    if booking["status"] != "CONFIRMED" or not booking["all_future"]:
        flash("This booking cannot be cancelled.", "error")
        return redirect(url_for("customer.booking_detail", booking_id=booking_id))
    with transaction() as cur:
        cur.execute("UPDATE booking SET status = 'CANCELLED' WHERE booking_id = %s AND customer_id = %s",
                    (booking_id, session["user_id"]))
        cur.execute("UPDATE ticket SET seat_no = NULL WHERE booking_id = %s", (booking_id,))
        cur.execute("UPDATE customer SET loyalty_points = GREATEST(loyalty_points - %s, 0) WHERE user_id = %s",
                    (int(booking["total_amount"] // 10), session["user_id"]))
    flash(f"Booking {booking['booking_ref']} has been cancelled and its seats were released.", "success")
    return redirect(url_for("customer.booking_detail", booking_id=booking_id))


@bp.route("/my/bookings/<int:booking_id>/delete", methods=["POST"])
@role_required("CUSTOMER")
def delete_booking(booking_id):
    """DELETE: remove a cancelled booking (its tickets are deleted by ON DELETE CASCADE)."""
    deleted = execute("DELETE FROM booking WHERE booking_id = %s AND customer_id = %s AND status = 'CANCELLED'",
                      (booking_id, session["user_id"]))
    if deleted:
        flash("The cancelled booking was removed from your history.", "success")
    else:
        flash("Only cancelled bookings can be removed.", "error")
    return redirect(url_for("customer.my_bookings"))


# ----------------------------------------------------------------------
# Profile (UPDATE app_user / customer, change password)
# ----------------------------------------------------------------------
@bp.route("/my/profile", methods=["GET", "POST"])
@login_required
def profile():
    uid = session["user_id"]
    if request.method == "POST":
        form = request.form
        if form.get("action") == "password":
            user = query("SELECT password_hash FROM app_user WHERE user_id = %s", (uid,), one=True)
            if not check_password_hash(user["password_hash"], form.get("current_password", "")):
                flash("Your current password is not correct.", "error")
            elif len(form.get("new_password", "")) < 8:
                flash("The new password must be at least 8 characters long.", "error")
            elif form.get("new_password") != form.get("confirm_password"):
                flash("The two new passwords do not match.", "error")
            else:
                execute("UPDATE app_user SET password_hash = %s WHERE user_id = %s",
                        (hash_password(form["new_password"]), uid))
                flash("Your password has been changed.", "success")
            return redirect(url_for("customer.profile"))

        first_name = form.get("first_name", "").strip()
        last_name = form.get("last_name", "").strip()
        email = form.get("email", "").strip().lower()
        if not first_name or not last_name or not EMAIL_RE.match(email):
            flash("Please enter your name and a valid e-mail address.", "error")
            return redirect(url_for("customer.profile"))
        try:
            with transaction() as cur:
                cur.execute("UPDATE app_user SET first_name = %s, last_name = %s, email = %s WHERE user_id = %s",
                            (first_name, last_name, email, uid))
                if session.get("role") == "CUSTOMER":
                    cur.execute("UPDATE customer SET phone = %s, birth_date = %s WHERE user_id = %s",
                                (form.get("phone", "").strip() or None, form.get("birth_date") or None, uid))
        except psycopg2.Error as exc:
            flash(error_message(exc, {"uq_app_user_email": "This e-mail is used by another account."}), "error")
            return redirect(url_for("customer.profile"))
        session["first_name"] = first_name
        flash("Your profile has been updated.", "success")
        return redirect(url_for("customer.profile"))

    user = query("SELECT u.user_id, u.username, u.email, u.first_name, u.last_name, u.role, u.created_at, "
                 "       c.phone, c.birth_date, c.loyalty_points, a.staff_no, a.job_title "
                 "FROM app_user u "
                 "LEFT JOIN customer c ON c.user_id = u.user_id "
                 "LEFT JOIN admin a    ON a.user_id = u.user_id "
                 "WHERE u.user_id = %s", (uid,), one=True)
    return render_template("profile.html", user=user)
