"""Realms, whether they are up, and the characters on them."""

import socket
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import pymysql
from flask import current_app

from . import db
from .gamedata import describe_character, expansion_from_builds

_CACHE_SECONDS = 30
_cache = {}
_cache_lock = threading.Lock()


def _accepts_connections(address, port):
    try:
        with socket.create_connection((address, port), timeout=1):
            return True
    except (OSError, UnicodeError):
        return False


def _is_up(target):
    """Tries the realm's addresses and remembers the answer for a while.

    realmlist.realmflags isn't used, because a server that crashes never
    marks itself as offline there.
    """
    with _cache_lock:
        checked, result = _cache.get(target, (None, False))
    if checked is not None and time.monotonic() - checked < _CACHE_SECONDS:
        return result
    addresses, port = target
    result = any(_accepts_connections(address, port) for address in addresses)
    with _cache_lock:
        _cache[target] = (time.monotonic(), result)
    return result


def _character_db(realm_id):
    name = current_app.config["SETTINGS"].character_dbs.get(realm_id)
    return name and f"`{name}`"


def _players_online(realm_id):
    if not (database := _character_db(realm_id)):
        return None
    try:
        return db.query_one(
            f"SELECT COUNT(*) AS n FROM {database}.`characters` WHERE `online` = 1"
        )["n"]
    except pymysql.MySQLError as error:
        current_app.logger.warning("Realm %s: can't count players: %s", realm_id, error)
        return None


def all_realms():
    return db.query(
        "SELECT `id`, `name`, `address`, `localAddress`, `port`, `realmbuilds` "
        f"FROM {db.realmd('realmlist')} ORDER BY `id`"
    )


def with_status():
    realms = all_realms()
    if not realms:
        return []
    targets = [
        (tuple(dict.fromkeys((realm["address"], realm["localAddress"]))), realm["port"])
        for realm in realms
    ]
    with ThreadPoolExecutor(max_workers=min(len(targets), 8)) as pool:
        states = list(pool.map(_is_up, targets))

    started = {
        row["realmid"]: row["starttime"]
        for row in db.query(
            f"SELECT `realmid`, MAX(`starttime`) AS `starttime` FROM {db.realmd('uptime')} "
            "GROUP BY `realmid`"
        )
    }
    now = time.time()
    return [
        {
            **realm,
            "expansion": expansion_from_builds(realm["realmbuilds"]),
            "up": up,
            "players": _players_online(realm["id"]) if up else None,
            "uptime": now - started[realm["id"]] if up and started.get(realm["id"]) else None,
        }
        for realm, up in zip(realms, states, strict=True)
    ]


def characters_by_realm(account_id):
    """The account's characters on each realm that has a character database.

    A realm's list is None when its database can't be read, so one broken
    realm doesn't hide the others.
    """
    result = []
    for realm in all_realms():
        if not (database := _character_db(realm["id"])):
            continue
        try:
            rows = db.query(
                "SELECT c.`guid`, c.`name`, c.`race`, c.`class`, c.`gender`, c.`level`, "
                "c.`zone`, c.`money`, c.`online`, c.`totaltime`, c.`logout_time`, "
                "g.`name` AS `guild`, r.`rname` AS `guild_rank` "
                f"FROM {database}.`characters` c "
                f"LEFT JOIN {database}.`guild_member` m ON m.`guid` = c.`guid` "
                f"LEFT JOIN {database}.`guild` g ON g.`guildid` = m.`guildid` "
                f"LEFT JOIN {database}.`guild_rank` r "
                "ON r.`guildid` = m.`guildid` AND r.`rid` = m.`rank` "
                "WHERE c.`account` = %s AND c.`deleteDate` IS NULL "
                "ORDER BY c.`level` DESC, c.`name`",
                (account_id,),
            )
            characters = [describe_character(row) for row in rows]
        except pymysql.MySQLError as error:
            current_app.logger.warning("Realm %s: can't read characters: %s", realm["id"], error)
            characters = None
        result.append({"realm": realm, "characters": characters})
    return result
