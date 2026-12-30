"""Accounts in the login database.

The rules here follow AccountMgr.cpp in the game servers, because the game
client has to be able to log in with whatever this site stores.
"""

import hmac
import re
from hashlib import sha1

import pymysql

from . import db

NAME_MIN, NAME_MAX = 3, 16
PASSWORD_MIN, PASSWORD_MAX = 8, 16  # the game client accepts at most 16
ADMINISTRATOR = 3

_COLUMNS = (
    "`id`, `username`, `sha_pass_hash`, `gmlevel`, `expansion`, `joindate`, "
    "`last_login`, `last_ip`, `locked`"
)
_ACTIVE_BAN = "`active` = 1 AND (`unbandate` > UNIX_TIMESTAMP() OR `unbandate` = `bandate`)"

_ASCII_UPPER = {code: code - 32 for code in range(ord("a"), ord("z") + 1)}


class AccountError(Exception):
    """Something is wrong with the player's input. The text is shown to them."""


def game_upper(text):
    """Uppercases a-z only, like the servers. str.upper() also changes é and ß."""
    return text.translate(_ASCII_UPPER)


def password_hash(username, password):
    # SHA-1 is weak, but it is the format the login server reads.
    return sha1(f"{game_upper(username)}:{game_upper(password)}".encode()).hexdigest().upper()  # noqa: S324


def check_password(account, password):
    expected = account["sha_pass_hash"].upper().encode()
    return hmac.compare_digest(password_hash(account["username"], password).encode(), expected)


def validate_password(password):
    if not PASSWORD_MIN <= len(password) <= PASSWORD_MAX:
        raise AccountError(f"Use a password of {PASSWORD_MIN} to {PASSWORD_MAX} characters.")
    if not re.fullmatch(r"[!-~]+", password):
        raise AccountError("Use only plain letters, numbers and symbols in the password.")


def get(account_id):
    return db.query_one(
        f"SELECT {_COLUMNS} FROM {db.realmd('account')} WHERE `id` = %s", (account_id,)
    )


def find(username):
    return db.query_one(
        f"SELECT {_COLUMNS} FROM {db.realmd('account')} WHERE `username` = %s", (username,)
    )


def create(username, password, expansion):
    if not re.fullmatch(rf"[A-Za-z0-9]{{{NAME_MIN},{NAME_MAX}}}", username):
        raise AccountError(
            f"Use {NAME_MIN} to {NAME_MAX} letters and numbers for the account name."
        )
    validate_password(password)

    username = game_upper(username)
    try:
        account_id = db.execute(
            f"INSERT INTO {db.realmd('account')} "
            "(`username`, `sha_pass_hash`, `joindate`, `expansion`) VALUES (%s, %s, NOW(), %s)",
            (username, password_hash(username, password), expansion),
        ).lastrowid
    except pymysql.IntegrityError:
        raise AccountError("That account name is taken.") from None
    db.execute(
        f"INSERT INTO {db.realmd('realmcharacters')} (`realmid`, `acctid`, `numchars`) "
        f"SELECT `id`, %s, 0 FROM {db.realmd('realmlist')}",
        (account_id,),
    )
    db.commit()
    return account_id


def set_password(account, password):
    validate_password(password)
    # Clearing v and s makes the login server build new ones from the hash.
    db.execute(
        f"UPDATE {db.realmd('account')} SET `sha_pass_hash` = %s, `v` = '0', `s` = '0' "
        "WHERE `id` = %s",
        (password_hash(account["username"], password), account["id"]),
    )
    db.commit()


def set_expansion(account_id, expansion):
    db.execute(
        f"UPDATE {db.realmd('account')} SET `expansion` = %s WHERE `id` = %s",
        (expansion, account_id),
    )
    db.commit()


def active_ban(account_id):
    return db.query_one(
        f"SELECT * FROM {db.realmd('account_banned')} WHERE `id` = %s AND {_ACTIVE_BAN} "
        "ORDER BY `unbandate` = `bandate` DESC, `unbandate` DESC LIMIT 1",
        (account_id,),
    )


def bans(account_id):
    return db.query(
        f"SELECT *, ({_ACTIVE_BAN}) AS `in_force` FROM {db.realmd('account_banned')} "
        "WHERE `id` = %s ORDER BY `bandate` DESC",
        (account_id,),
    )


def ban(account_id, hours, reason, banned_by):
    """Bans an account. Zero hours means for good (unbandate = bandate)."""
    db.execute(
        f"INSERT INTO {db.realmd('account_banned')} "
        "(`id`, `bandate`, `unbandate`, `bannedby`, `banreason`, `active`) "
        "VALUES (%s, UNIX_TIMESTAMP(), UNIX_TIMESTAMP() + %s, %s, %s, 1) "
        "ON DUPLICATE KEY UPDATE `unbandate` = VALUES(`unbandate`), "
        "`bannedby` = VALUES(`bannedby`), `banreason` = VALUES(`banreason`), `active` = 1",
        (account_id, hours * 3600, banned_by, reason),
    )
    db.commit()


def unban(account_id):
    db.execute(
        f"UPDATE {db.realmd('account_banned')} SET `active` = 0 WHERE `id` = %s", (account_id,)
    )
    db.commit()


def search(text, page, page_size):
    """One page of accounts whose name contains the text, and the total count."""
    escaped = re.sub(r"([!%_])", r"!\1", text)
    where, args = "WHERE `username` LIKE %s ESCAPE '!'", (f"%{escaped}%",)
    total = db.query_one(f"SELECT COUNT(*) AS n FROM {db.realmd('account')} {where}", args)["n"]
    rows = db.query(
        f"SELECT {_COLUMNS}, EXISTS(SELECT 1 FROM {db.realmd('account_banned')} b "
        f"WHERE b.`id` = a.`id` AND {_ACTIVE_BAN}) AS `banned` "
        f"FROM {db.realmd('account')} a {where} ORDER BY `id` DESC LIMIT %s OFFSET %s",
        (*args, page_size, (page - 1) * page_size),
    )
    return rows, total


def statistics():
    return db.query_one(
        f"SELECT (SELECT COUNT(*) FROM {db.realmd('account')}) AS `accounts`, "
        f"(SELECT COUNT(*) FROM {db.realmd('account')} "
        "WHERE `joindate` > NOW() - INTERVAL 7 DAY) AS `new_accounts`, "
        f"(SELECT COUNT(DISTINCT `id`) FROM {db.realmd('account_banned')} "
        f"WHERE {_ACTIVE_BAN}) AS `banned`"
    )
