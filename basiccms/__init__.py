"""BasicCMS: a small website for MaNGOS servers."""

import os
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pymysql
from flask import Flask, g, render_template
from flask_wtf.csrf import CSRFError
from werkzeug.exceptions import HTTPException
from werkzeug.middleware.proxy_fix import ProxyFix

from . import accounts, admin, auth, db, site
from .config import load_secret_key, load_settings
from .extensions import csrf, limiter
from .gamedata import ACCOUNT_LEVELS, EXPANSIONS, duration

ROOT = Path(__file__).resolve().parent.parent

_ERRORS = {
    403: ("Not allowed", "Your account can't open this page."),
    404: ("Page not found", "There is nothing at this address."),
    429: ("Too many attempts", "Wait a while, then try again."),
}


def _date(value):
    """Formats a DATETIME value or a Unix time."""
    if not value:
        return "Never"
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M")
    return datetime.fromtimestamp(value, UTC).astimezone().strftime("%Y-%m-%d %H:%M")


def create_app(settings=None, **overrides):
    app = Flask(__name__)
    if settings is None:
        path = Path(os.environ.get("BASICCMS_CONFIG", ROOT / "config.ini")).resolve()
        settings = load_settings(path)
        app.secret_key = load_secret_key(path.parent)
    app.config.update(
        SETTINGS=settings,
        MAX_CONTENT_LENGTH=64 * 1024,
        PERMANENT_SESSION_LIFETIME=timedelta(days=7),
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=settings.https,
        WTF_CSRF_TIME_LIMIT=None,
    )
    app.config.update(overrides)
    if settings.behind_proxy:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1, x_host=1)

    csrf.init_app(app)
    limiter.init_app(app)
    app.register_blueprint(site.bp)
    app.register_blueprint(admin.bp)
    app.teardown_appcontext(db.close)

    app.add_template_filter(_date, "date")
    app.add_template_filter(duration, "duration")

    @app.context_processor
    def template_globals():
        me = auth.current_account()
        return {
            "site": settings,
            "me": me,
            "me_is_admin": auth.is_admin(me),
            "limits": accounts,
            "expansion_names": EXPANSIONS,
            "level_names": ACCOUNT_LEVELS,
        }

    @app.after_request
    def security_headers(response):
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
        )
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "same-origin"
        if response.mimetype == "text/html":
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.errorhandler(CSRFError)
    def csrf_error(_error):
        return _error_page("Form expired", "Go back, reload the page and send the form again.", 400)

    @app.errorhandler(HTTPException)
    def http_error(error):
        title, text = _ERRORS.get(error.code, (error.name, "The request could not be handled."))
        return _error_page(title, text, error.code)

    @app.errorhandler(pymysql.MySQLError)
    def database_error(error):
        app.logger.error("Database error: %s", error, exc_info=error)
        g.account = None  # don't ask the database again for the error page
        return _error_page("The database can't be reached", "Try again in a few minutes.", 503)

    def _error_page(title, text, code):
        return render_template("error.html", title=title, text=text), code

    return app
