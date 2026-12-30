"""The pages for administrators (gmlevel 3 and up)."""

from flask import Blueprint, abort, current_app, flash, redirect, render_template, request, url_for

from . import accounts, auth, realms
from .gamedata import EXPANSIONS

bp = Blueprint("admin", __name__, url_prefix="/admin")

PAGE_SIZE = 50
BAN_HOURS = {24: "1 day", 24 * 7: "7 days", 24 * 30: "30 days", 0: "Permanent"}


def _can_manage(target):
    # Same rule as the game servers: only accounts of a lower rank.
    return target["gmlevel"] < auth.current_account()["gmlevel"]


def _get_or_404(account_id):
    return accounts.get(account_id) or abort(404)


def _get_managed(account_id):
    target = _get_or_404(account_id)
    if not _can_manage(target):
        abort(403)
    return target


def _done(target, action, message):
    current_app.logger.warning(
        "Admin %s: %s account %s", auth.current_account()["username"], action, target["username"]
    )
    flash(message)
    return redirect(url_for("admin.account", account_id=target["id"]))


@bp.get("/")
@auth.admin_required
def dashboard():
    text = request.args.get("q", "").strip()[:32]
    page = min(max(request.args.get("page", 1, type=int), 1), 1_000_000)
    rows, total = accounts.search(text, page, PAGE_SIZE)
    return render_template(
        "admin/dashboard.html",
        stats=accounts.statistics(),
        realms=realms.with_status(),
        accounts=rows,
        total=total,
        q=text,
        page=page,
        pages=max((total + PAGE_SIZE - 1) // PAGE_SIZE, 1),
    )


@bp.get("/accounts/<int:account_id>")
@auth.admin_required
def account(account_id):
    target = _get_or_404(account_id)
    return render_template(
        "admin/account.html",
        target=target,
        can_manage=_can_manage(target),
        ban=accounts.active_ban(account_id),
        bans=accounts.bans(account_id),
        ban_hours=BAN_HOURS,
        expansions=EXPANSIONS,
        realms=realms.characters_by_realm(account_id),
    )


@bp.post("/accounts/<int:account_id>/ban")
@auth.admin_required
def ban(account_id):
    target = _get_managed(account_id)
    hours = request.form.get("hours", type=int)
    reason = request.form.get("reason", "").strip()
    if hours not in BAN_HOURS or not 1 <= len(reason) <= 255:
        flash("Choose a length and give a reason of up to 255 characters.", "error")
        return redirect(url_for("admin.account", account_id=account_id))
    if accounts.active_ban(account_id):
        flash("This account is already banned.", "error")
        return redirect(url_for("admin.account", account_id=account_id))
    accounts.ban(account_id, hours, reason, auth.current_account()["username"])
    return _done(
        target, "banned", "Account banned. A player who is in the game stays until logout."
    )


@bp.post("/accounts/<int:account_id>/unban")
@auth.admin_required
def unban(account_id):
    target = _get_managed(account_id)
    accounts.unban(account_id)
    return _done(target, "unbanned", "Ban lifted.")


@bp.post("/accounts/<int:account_id>/password")
@auth.admin_required
def reset_password(account_id):
    target = _get_managed(account_id)
    try:
        accounts.set_password(target, request.form.get("new_password", ""))
    except accounts.AccountError as error:
        flash(str(error), "error")
        return redirect(url_for("admin.account", account_id=account_id))
    return _done(target, "reset the password of", "Password reset.")


@bp.post("/accounts/<int:account_id>/expansion")
@auth.admin_required
def set_expansion(account_id):
    target = _get_managed(account_id)
    expansion = request.form.get("expansion", type=int)
    if expansion not in EXPANSIONS:
        abort(400)
    accounts.set_expansion(account_id, expansion)
    return _done(target, "changed the expansion of", "Expansion changed.")
