"""Authentication (who are you?) and authorization (what may you do?).

* Passwords are never stored. Only a salted PBKDF2-SHA256 hash produced by
  werkzeug.security.generate_password_hash is kept in app_user.password_hash.
* After a successful login the user id and the role are stored in the
  signed session cookie.
* The decorators login_required and role_required protect the views.
"""
import re
from functools import wraps

import psycopg2
from flask import (Blueprint, abort, flash, redirect, render_template, request,
                   session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

from .db import error_message, query, transaction

bp = Blueprint("auth", __name__)

HASH_METHOD = "pbkdf2:sha256:600000"
USERNAME_RE = re.compile(r"^[A-Za-z0-9._-]{3,30}$")
EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def hash_password(password):
    return generate_password_hash(password, method=HASH_METHOD)


# ----------------------------------------------------------------------
# Decorators
# ----------------------------------------------------------------------
def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            flash("Please log in first.", "info")
            return redirect(url_for("auth.login", next=request.full_path))
        return view(*args, **kwargs)
    return wrapped


def role_required(*roles):
    """Allow the view only for the given roles, e.g. @role_required("ADMIN")."""
    def decorator(view):
        @wraps(view)
        @login_required
        def wrapped(*args, **kwargs):
            if session.get("role") not in roles:
                abort(403, description="You do not have permission to open this page.")
            return view(*args, **kwargs)
        return wrapped
    return decorator


# ----------------------------------------------------------------------
# Views
# ----------------------------------------------------------------------
@bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = query("SELECT user_id, username, password_hash, first_name, role "
                     "FROM app_user WHERE username = %s", (username,), one=True)
        if user is None or not check_password_hash(user["password_hash"], password):
            flash("Wrong username or password.", "error")
            return render_template("login.html", username=username), 401

        session.clear()                      # new session after login
        session["user_id"] = user["user_id"]
        session["username"] = user["username"]
        session["first_name"] = user["first_name"]
        session["role"] = user["role"]
        flash(f"Welcome, {user['first_name']}!", "success")

        next_url = request.args.get("next", "")
        if next_url.startswith("/") and not next_url.startswith("//"):
            return redirect(next_url)
        if user["role"] == "ADMIN":
            return redirect(url_for("admin.dashboard"))
        return redirect(url_for("main.index"))
    return render_template("login.html")


@bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    flash("You have been logged out.", "info")
    return redirect(url_for("main.index"))


@bp.route("/register", methods=["GET", "POST"])
def register():
    """Sign-up form for customers. Creates one APP_USER row and one CUSTOMER row."""
    form = request.form
    if request.method == "POST":
        username = form.get("username", "").strip()
        email = form.get("email", "").strip().lower()
        first_name = form.get("first_name", "").strip()
        last_name = form.get("last_name", "").strip()
        phone = form.get("phone", "").strip() or None
        birth_date = form.get("birth_date") or None
        password = form.get("password", "")

        errors = []
        if not USERNAME_RE.match(username):
            errors.append("Username must be 3-30 characters (letters, digits, . _ -).")
        if not EMAIL_RE.match(email):
            errors.append("Please enter a valid e-mail address.")
        if not first_name or not last_name:
            errors.append("First name and last name are required.")
        if len(password) < 8:
            errors.append("Password must be at least 8 characters long.")
        if password != form.get("confirm", ""):
            errors.append("The two passwords do not match.")
        if errors:
            for e in errors:
                flash(e, "error")
            return render_template("register.html", form=form), 400

        try:
            with transaction() as cur:
                cur.execute(
                    "INSERT INTO app_user (username, password_hash, email, first_name, last_name, role) "
                    "VALUES (%s, %s, %s, %s, %s, 'CUSTOMER') RETURNING user_id",
                    (username, hash_password(password), email, first_name, last_name))
                user_id = cur.fetchone()["user_id"]
                cur.execute("INSERT INTO customer (user_id, phone, birth_date) VALUES (%s, %s, %s)",
                            (user_id, phone, birth_date))
        except psycopg2.Error as exc:
            flash(error_message(exc, {
                "uq_app_user_username": "This username is already taken.",
                "uq_app_user_email": "An account with this e-mail already exists.",
            }), "error")
            return render_template("register.html", form=form), 400

        session.clear()
        session.update(user_id=user_id, username=username, first_name=first_name, role="CUSTOMER")
        flash("Your account has been created. You can now book flights.", "success")
        return redirect(url_for("main.index"))
    return render_template("register.html", form=form)
