"""One database connection per request, opened when it is first needed."""

import pymysql
from flask import current_app, g


def connection():
    if "db" not in g:
        settings = current_app.config["SETTINGS"]
        g.db = pymysql.connect(
            host=settings.db_host,
            port=settings.db_port,
            user=settings.db_user,
            password=settings.db_password,
            charset="utf8mb4",
            connect_timeout=5,
            read_timeout=15,
            write_timeout=15,
            cursorclass=pymysql.cursors.DictCursor,
        )
    return g.db


def query(sql, args=()):
    with connection().cursor() as cursor:
        cursor.execute(sql, args)
        return cursor.fetchall()


def query_one(sql, args=()):
    rows = query(sql, args)
    return rows[0] if rows else None


def execute(sql, args=()):
    """Runs a statement and returns the cursor. Call commit() to save."""
    with connection().cursor() as cursor:
        cursor.execute(sql, args)
        return cursor


def commit():
    connection().commit()


def realmd(table):
    """The full, quoted name of a table in the login database."""
    return f"`{current_app.config['SETTINGS'].realmd}`.`{table}`"


def close(_error=None):
    if (db := g.pop("db", None)) is not None:
        db.close()
