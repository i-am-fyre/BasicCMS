"""The pages for visitors and players."""

import random

from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, url_for

from . import accounts, auth, realms
from .extensions import limiter
from .gamedata import EXPANSIONS

bp = Blueprint("site", __name__)


def _failed(response):
    return response.status_code != 302


def _succeeded(response):
    return response.status_code == 302


def _safe_next(target):
    """Only follow paths on this site, never another host."""
    if target and target.startswith("/") and target[1:2] not in ("/", "\\"):
        if target.isprintable():
            return target
    return None


@bp.get("/")
def index():
    return render_template("index.html", realms=realms.with_status(), scene=random.randint(1, 5))


@bp.route("/login", methods=["GET", "POST"])
@limiter.limit("10 per minute", methods=["POST"], deduct_when=_failed)
def login():
    if auth.current_account():
        return redirect(url_for("site.account"))
    username = request.form.get("username", "").strip()
    if request.method == "POST":
        account = accounts.find(username)
        if not account or not accounts.check_password(account, request.form.get("password", "")):
            flash("The account name or password is wrong.", "error")
        elif accounts.active_ban(account["id"]):
            flash("This account is banned.", "error")
        else:
            auth.log_in(account)
            return redirect(_safe_next(request.args.get("next")) or url_for("site.account"))
    return render_template("login.html", username=username)


@bp.post("/logout")
def logout():
    auth.log_out()
    return redirect(url_for("site.index"))


@bp.route("/register", methods=["GET", "POST"])
@limiter.limit("5 per hour", methods=["POST"], deduct_when=_succeeded)
def register():
    settings = current_app.config["SETTINGS"]
    if not settings.registration:
        abort(404)
    if auth.current_account():
        return redirect(url_for("site.account"))

    form = request.form
    username = form.get("username", "").strip()
    expansion = form.get("expansion", type=int, default=max(settings.expansions))
    if request.method == "POST":
        password = form.get("password", "")
        try:
            if expansion not in settings.expansions:
                raise accounts.AccountError("Choose one of the listed expansions.")
            if password != form.get("password_again", ""):
                raise accounts.AccountError("The two passwords don't match.")
            account_id = accounts.create(username, password, expansion)
        except accounts.AccountError as error:
            flash(str(error), "error")
        else:
            auth.log_in(accounts.get(account_id))
            flash("Your account is ready. Log in to the game with the same name and password.")
            return redirect(url_for("site.account"))
    return render_template(
        "register.html",
        username=username,
        expansion=expansion,
        expansions={key: EXPANSIONS[key] for key in settings.expansions},
    )


@bp.get("/account")
@auth.login_required
def account():
    return render_template(
        "account.html", realms=realms.characters_by_realm(auth.current_account()["id"])
    )


@bp.post("/account/password")
@auth.login_required
@limiter.limit("10 per hour")
def change_password():
    me = auth.current_account()
    new_password = request.form.get("new_password", "")
    try:
        if not accounts.check_password(me, request.form.get("old_password", "")):
            raise accounts.AccountError("Your current password is wrong.")
        if new_password != request.form.get("new_password_again", ""):
            raise accounts.AccountError("The two new passwords don't match.")
        accounts.set_password(me, new_password)
    except accounts.AccountError as error:
        flash(str(error), "error")
    else:
        auth.log_in(accounts.get(me["id"]))
        flash("Password changed. Use the new one in the game too.")
    return redirect(url_for("site.account"))
