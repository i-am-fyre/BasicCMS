"""Who is logged in, and what they may do."""

import hmac
from functools import wraps
from hashlib import sha256

from flask import abort, current_app, flash, g, redirect, request, session, url_for

from . import accounts


def _fingerprint(account):
    # Changes with the password, so a password change ends other sessions.
    key = current_app.secret_key.encode()
    return hmac.new(key, account["sha_pass_hash"].upper().encode(), sha256).hexdigest()


def log_in(account):
    session.clear()
    session["account_id"] = account["id"]
    session["fingerprint"] = _fingerprint(account)
    session.permanent = True
    g.account = account


def log_out():
    session.clear()
    g.account = None


def current_account():
    """The logged-in account, read fresh so bans and rank changes apply at once."""
    if "account" not in g:
        g.account = None
        if "account_id" in session:
            account = accounts.get(session["account_id"])
            if (
                account
                and hmac.compare_digest(session.get("fingerprint", ""), _fingerprint(account))
                and not accounts.active_ban(account["id"])
            ):
                g.account = account
            else:
                session.clear()
    return g.account


def is_admin(account):
    return bool(account) and account["gmlevel"] >= accounts.ADMINISTRATOR


def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if not current_account():
            flash("Log in to continue.", "error")
            target = request.path if request.method == "GET" else None
            return redirect(url_for("site.login", next=target))
        return view(*args, **kwargs)

    return wrapped


def admin_required(view):
    @wraps(view)
    @login_required
    def wrapped(*args, **kwargs):
        if not is_admin(current_account()):
            abort(403)
        return view(*args, **kwargs)

    return wrapped
