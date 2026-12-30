"""Test setup.

The page tests need a MariaDB or MySQL server where they may create and drop
the databases basiccms_test_realmd and basiccms_test_characters:

    BASICCMS_TEST_DB_USER, BASICCMS_TEST_DB_PASSWORD
    BASICCMS_TEST_DB_HOST (127.0.0.1), BASICCMS_TEST_DB_PORT (3306)

Without BASICCMS_TEST_DB_USER those tests are skipped.
"""

import os
import re
from pathlib import Path

import pymysql
import pytest

from basiccms import accounts, create_app, realms
from basiccms.config import Settings
from basiccms.extensions import limiter

REALMD = "basiccms_test_realmd"
CHARACTERS = "basiccms_test_characters"


class Database:
    """Direct access to the test databases, separate from the site's own."""

    def __init__(self, connection):
        self.connection = connection

    def run(self, sql, args=()):
        with self.connection.cursor() as cursor:
            cursor.execute(sql, args)
            return cursor.fetchall()

    def add_account(self, name, password="password1", gmlevel=0):
        self.run(
            f"INSERT INTO {REALMD}.account (username, sha_pass_hash, gmlevel, joindate) "
            "VALUES (%s, %s, %s, NOW())",
            (name, accounts.password_hash(name, password), gmlevel),
        )
        return self.account(name)["id"]

    def account(self, name):
        rows = self.run(f"SELECT * FROM {REALMD}.account WHERE username = %s", (name,))
        return rows[0] if rows else None


@pytest.fixture(scope="session")
def server():
    user = os.environ.get("BASICCMS_TEST_DB_USER")
    if not user:
        pytest.skip("BASICCMS_TEST_DB_USER is not set")
    settings = Settings(
        db_host=os.environ.get("BASICCMS_TEST_DB_HOST", "127.0.0.1"),
        db_port=int(os.environ.get("BASICCMS_TEST_DB_PORT", "3306")),
        db_user=user,
        db_password=os.environ.get("BASICCMS_TEST_DB_PASSWORD", ""),
        realmd=REALMD,
        # Realm 2 points at a database that doesn't exist; realm 3 has none.
        character_dbs={1: CHARACTERS, 2: "basiccms_test_missing"},
        expansions=[0, 1, 2],
    )
    connection = pymysql.connect(
        host=settings.db_host,
        port=settings.db_port,
        user=settings.db_user,
        password=settings.db_password,
        autocommit=True,
        cursorclass=pymysql.cursors.DictCursor,
    )
    database = Database(connection)
    folder = Path(__file__).parent
    for name, schema in ((REALMD, "schema_realmd.sql"), (CHARACTERS, "schema_characters.sql")):
        database.run(f"DROP DATABASE IF EXISTS {name}")
        database.run(f"CREATE DATABASE {name}")
        connection.select_db(name)
        script = re.sub(r"^--.*$", "", (folder / schema).read_text(), flags=re.M)
        for statement in filter(str.strip, script.split(";")):
            database.run(statement)
    yield settings, database
    for name in (REALMD, CHARACTERS):
        database.run(f"DROP DATABASE {name}")
    connection.close()


@pytest.fixture
def database(server):
    _, database = server
    for table in ("account_banned", "account", "realmlist", "realmcharacters", "uptime"):
        database.run(f"DELETE FROM {REALMD}.{table}")
    for table in ("characters", "guild", "guild_member", "guild_rank"):
        database.run(f"DELETE FROM {CHARACTERS}.{table}")
    # Port 1 is closed, so these realms are offline.
    database.run(
        f"INSERT INTO {REALMD}.realmlist (id, name, port, realmbuilds) VALUES "
        "(1, 'First Realm', 1, '5875 6005 6141'), (2, 'Broken Realm', 1, ''), "
        "(3, 'Unlisted Realm', 1, '')"
    )
    return database


@pytest.fixture
def app(server, database):
    settings, _ = server
    realms._cache.clear()
    app = create_app(
        settings,
        SECRET_KEY="test",
        TESTING=True,
        PROPAGATE_EXCEPTIONS=False,
        WTF_CSRF_ENABLED=False,
    )
    with app.app_context():
        limiter.reset()
    return app


@pytest.fixture
def client(app):
    return app.test_client()


@pytest.fixture
def log_in(app):
    """Returns a client that is logged in with the given account."""

    def _log_in(name, password="password1"):
        client = app.test_client()
        response = client.post("/login", data={"username": name, "password": password})
        assert response.status_code == 302
        return client

    return _log_in
