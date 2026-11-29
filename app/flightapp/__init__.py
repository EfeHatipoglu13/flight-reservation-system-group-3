"""Flight Reservation System - Flask application factory.

The application is split into four blueprints:
    auth      - register, login, logout (+ login_required / role_required decorators)
    main      - public pages: home, flight search, flight details
    customer  - booking, my bookings, cancel booking, profile   (role CUSTOMER)
    admin     - dashboard and management pages                  (role ADMIN)
"""
import os
import secrets
from datetime import date, datetime

from flask import Flask, abort, render_template, request, session

from . import db


def create_app():
    app = Flask(__name__)
    app.config.update(
        # signs the session cookie; a random key is generated if none is given
        SECRET_KEY=os.environ.get("SECRET_KEY") or secrets.token_hex(32),
        DATABASE_URL=os.environ.get(
            "DATABASE_URL", "postgresql://flightuser:flightpass@localhost:5432/flightdb"),
        SESSION_COOKIE_HTTPONLY=True,      # JavaScript cannot read the session cookie
        SESSION_COOKIE_SAMESITE="Lax",
    )

    db.init_app(app)

    from .auth import bp as auth_bp
    from .main import bp as main_bp
    from .customer import bp as customer_bp
    from .admin import bp as admin_bp
    app.register_blueprint(auth_bp)
    app.register_blueprint(main_bp)
    app.register_blueprint(customer_bp)
    app.register_blueprint(admin_bp)

    # ------------------------------------------------------------------
    # CSRF protection: every POST form must send the token stored in the
    # user's session (see the csrf_token() call in the templates).
    # ------------------------------------------------------------------
    @app.before_request
    def csrf_protect():
        if request.method == "POST":
            token = session.get("_csrf_token")
            if not token or token != request.form.get("_csrf_token"):
                abort(400, description="The form has expired. Please go back, reload the page and try again.")

    def csrf_token():
        if "_csrf_token" not in session:
            session["_csrf_token"] = secrets.token_hex(16)
        return session["_csrf_token"]

    app.jinja_env.globals["csrf_token"] = csrf_token

    # ------------------------------------------------------------------
    # Template filters used to format values coming from the database
    # ------------------------------------------------------------------
    @app.template_filter("money")
    def money(value):
        if value is None:
            return "-"
        return f"{value:,.2f} TL"

    @app.template_filter("dt")
    def format_datetime(value):
        if isinstance(value, datetime):
            return value.strftime("%d %b %Y, %H:%M")
        if isinstance(value, date):
            return value.strftime("%d %b %Y")
        return value or "-"

    @app.template_filter("hm")
    def hour_minute(value):
        return value.strftime("%H:%M") if isinstance(value, datetime) else value

    @app.template_filter("duration")
    def duration(minutes):
        if minutes is None:
            return "-"
        return f"{minutes // 60}h {minutes % 60:02d}m"

    @app.template_filter("pretty")
    def pretty(value):
        """CREDIT_CARD -> Credit card"""
        return str(value).replace("_", " ").capitalize() if value else "-"

    # ------------------------------------------------------------------
    # Error pages
    # ------------------------------------------------------------------
    @app.errorhandler(400)
    @app.errorhandler(403)
    @app.errorhandler(404)
    def client_error(error):
        return render_template("error.html", error=error), error.code

    @app.errorhandler(500)
    def server_error(error):
        return render_template("error.html", error=error), 500

    return app
