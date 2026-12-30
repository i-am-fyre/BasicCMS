"""Tests of the pages against a real database."""

import socket
import time

import pytest

from basiccms import accounts, create_app, realms

from .conftest import CHARACTERS, REALMD

NEW = {
    "username": "Newbie",
    "password": "Secret12",
    "password_again": "Secret12",
    "expansion": "1",
}


def ban(database, account_id, length=3600, active=1):
    database.run(
        f"INSERT INTO {REALMD}.account_banned VALUES "
        "(%s, UNIX_TIMESTAMP(), UNIX_TIMESTAMP() + %s, 'GM', 'Botting', %s)",
        (account_id, length, active),
    )


# Visitors


def test_home_lists_realms(client):
    page = client.get("/").text
    assert "First Realm" in page
    assert "Offline" in page
    assert "Online" not in page


def test_home_shows_a_running_realm(client, database):
    database.run(
        f"INSERT INTO {CHARACTERS}.characters (guid, account, name, online) "
        "VALUES (1, 1, 'A', 1), (2, 1, 'B', 1), (3, 1, 'C', 0)"
    )
    with socket.create_server(("127.0.0.1", 0)) as listener:
        database.run(
            f"UPDATE {REALMD}.realmlist SET port = %s WHERE id = 1", (listener.getsockname()[1],)
        )
        database.run(
            f"INSERT INTO {REALMD}.uptime (realmid, starttime) VALUES (1, %s)",
            (int(time.time()) - 7230,),
        )
        found = {}
        with client.application.app_context():
            found = {realm["id"]: realm for realm in realms.with_status()}
    assert found[1]["up"] and found[1]["players"] == 2
    assert 7200 < found[1]["uptime"] < 7300
    assert not found[2]["up"]


def test_security_headers(client):
    headers = client.get("/").headers
    assert "default-src 'self'" in headers["Content-Security-Policy"]
    assert headers["Cache-Control"] == "no-store"


@pytest.mark.parametrize("path", ["/account", "/admin/", "/admin/accounts/1"])
def test_private_pages_need_a_login(client, path):
    response = client.get(path)
    assert response.status_code == 302
    assert response.location.startswith("/login")


@pytest.mark.parametrize(
    "path",
    [
        "/account/password",
        "/admin/accounts/1/ban",
        "/admin/accounts/1/unban",
        "/admin/accounts/1/password",
        "/admin/accounts/1/expansion",
    ],
)
def test_private_actions_need_a_login(client, path):
    assert client.post(path).location.startswith("/login")


# Registration


def test_register(client, database):
    assert client.post("/register", data=NEW).location == "/account"
    account = database.account("newbie")
    assert account["username"] == "NEWBIE"
    assert account["sha_pass_hash"] == accounts.password_hash("NEWBIE", "SECRET12")
    assert account["expansion"] == 1
    assert account["gmlevel"] == 0
    assert account["joindate"] is not None
    rows = database.run(
        f"SELECT * FROM {REALMD}.realmcharacters WHERE acctid = %s", (account["id"],)
    )
    assert sorted(row["realmid"] for row in rows) == [1, 2, 3]
    assert "NEWBIE" in client.get("/account").text


@pytest.mark.parametrize(
    "change",
    [
        {"username": "ab"},
        {"username": "a" * 17},
        {"username": "bad name"},
        {"username": "name\n"[:4] + "!"},
        {"username": "Ünicode"},
        {"password": "short", "password_again": "short"},
        {"password_again": "different"},
        {"expansion": "4"},
        {"username": "TAKEN"},
    ],
)
def test_register_refuses_bad_input(client, database, change):
    database.add_account("TAKEN")
    response = client.post("/register", data=NEW | change)
    assert response.status_code == 200
    assert 'role="alert"' in response.text
    assert database.run(f"SELECT COUNT(*) AS n FROM {REALMD}.account")[0]["n"] == 1


def test_registration_can_be_closed(app, client, monkeypatch):
    monkeypatch.setattr(app.config["SETTINGS"], "registration", False)
    assert client.post("/register", data=NEW).status_code == 404
    assert "/register" not in client.get("/").text


def test_registration_is_limited(app):
    for number in range(5):
        response = app.test_client().post("/register", data=NEW | {"username": f"user{number}"})
        assert response.status_code == 302
    assert app.test_client().post("/register", data=NEW).status_code == 429


# Logging in


def test_login_and_logout(client, database):
    database.add_account("PLAYER")
    response = client.post("/login", data={"username": "player", "password": "PASSWORD1"})
    assert response.location == "/account"
    assert client.get("/account").status_code == 200
    assert client.get("/logout").status_code == 405
    client.post("/logout")
    assert client.get("/account").status_code == 302


def test_login_returns_to_the_page(client, database):
    database.add_account("PLAYER")
    data = {"username": "PLAYER", "password": "password1"}
    assert client.post("/login?next=//evil.example", data=data).location == "/account"
    client.post("/logout")
    assert client.post("/login?next=/admin/", data=data).location == "/admin/"


def test_login_failures_look_the_same(client, database):
    database.add_account("PLAYER")
    pages = [
        client.post("/login", data={"username": name, "password": "wrong"}).text
        for name in ("PLAYER", "NOBODY")
    ]
    assert "is wrong" in pages[0]
    assert pages[0].replace("PLAYER", "NOBODY") == pages[1]


def test_failed_logins_are_limited(client):
    codes = [
        client.post("/login", data={"username": "x", "password": "y"}).status_code
        for _ in range(11)
    ]
    assert codes == [200] * 10 + [429]


@pytest.mark.parametrize(
    ("length", "active", "allowed"),
    [(3600, 1, False), (0, 1, False), (-10, 1, True), (3600, 0, True)],
)
def test_bans_apply_to_the_site(client, database, length, active, allowed):
    ban(database, database.add_account("PLAYER"), length, active)
    response = client.post("/login", data={"username": "PLAYER", "password": "password1"})
    assert (response.status_code == 302) is allowed


def test_a_ban_ends_the_session(log_in, database):
    account_id = database.add_account("PLAYER")
    client = log_in("PLAYER")
    ban(database, account_id)
    assert client.get("/account").status_code == 302


def test_forms_need_a_token(server, database):
    settings, _ = server
    client = create_app(settings, SECRET_KEY="test", TESTING=True).test_client()
    response = client.post("/register", data=NEW)
    assert response.status_code == 400
    assert "Form expired" in response.text
    assert database.account("NEWBIE") is None


# The account page


def test_change_password(log_in, database):
    account_id = database.add_account("PLAYER")
    database.run(f"UPDATE {REALMD}.account SET v = 'x', s = 'y' WHERE id = %s", (account_id,))
    here, elsewhere = log_in("PLAYER"), log_in("PLAYER")
    response = here.post(
        "/account/password",
        data={
            "old_password": "password1",
            "new_password": "different2",
            "new_password_again": "different2",
        },
    )
    assert response.status_code == 302
    account = database.account("PLAYER")
    assert account["sha_pass_hash"] == accounts.password_hash("PLAYER", "different2")
    assert (account["v"], account["s"]) == ("0", "0")
    assert here.get("/account").status_code == 200
    assert elsewhere.get("/account").status_code == 302


@pytest.mark.parametrize(
    ("old", "new", "again"),
    [
        ("wrong", "different2", "different2"),
        ("password1", "different2", "different3"),
        ("password1", "short", "short"),
    ],
)
def test_change_password_refuses_bad_input(log_in, database, old, new, again):
    database.add_account("PLAYER")
    before = database.account("PLAYER")
    log_in("PLAYER").post(
        "/account/password",
        data={"old_password": old, "new_password": new, "new_password_again": again},
    )
    assert database.account("PLAYER") == before


def test_characters(log_in, database):
    account_id = database.add_account("PLAYER")
    other_id = database.add_account("OTHER")
    database.run(
        f"INSERT INTO {CHARACTERS}.characters "
        "(guid, account, name, race, class, gender, level, money, zone, deleteDate) VALUES "
        "(1, %s, 'Guilded', 1, 1, 0, 60, 1234567, 12, NULL), "
        "(2, %s, 'Loner', 26, 10, 1, 5, 0, 5736, NULL), "
        "(3, %s, 'Deleted', 2, 1, 0, 9, 0, 1, 1700000000), "
        "(4, %s, 'Stranger', 2, 1, 0, 9, 0, 1, NULL)",
        (account_id, account_id, account_id, other_id),
    )
    database.run(f"INSERT INTO {CHARACTERS}.guild VALUES (7, '<b>Best</b>')")
    database.run(f"INSERT INTO {CHARACTERS}.guild_member VALUES (7, 1, 1), (7, 4, 0)")
    database.run(f"INSERT INTO {CHARACTERS}.guild_rank VALUES (7, 0, 'Boss'), (7, 1, 'Officer')")

    page = log_in("PLAYER").get("/account").text
    assert page.index("Guilded") < page.index("Loner")
    assert "Officer of &lt;&lt;b&gt;Best&lt;/b&gt;&gt;" in page
    assert "123g 45s 67c" in page
    assert "Elwynn Forest" in page
    assert "The Wandering Isle" in page
    for hidden in ("Deleted", "Stranger", "Boss", "Unlisted Realm"):
        assert hidden not in page
    # A realm with a missing database doesn't break the page.
    assert "Broken Realm" in page
    assert "can&#39;t be shown" in page or "can't be shown" in page


# Administration


@pytest.mark.parametrize("gmlevel", [0, 1, 2])
def test_admin_pages_need_an_administrator(log_in, database, gmlevel):
    account_id = database.add_account("PLAYER", gmlevel=gmlevel)
    client = log_in("PLAYER")
    assert client.get("/admin/").status_code == 403
    assert client.get(f"/admin/accounts/{account_id}").status_code == 403
    assert client.post(f"/admin/accounts/{account_id}/expansion").status_code == 403


def test_admin_search(log_in, database):
    database.add_account("BOSS", gmlevel=3)
    ban(database, database.add_account("ODD_NAME"))
    database.add_account("ODDXNAME")
    client = log_in("BOSS")
    assert "ODDXNAME" in client.get("/admin/").text
    page = client.get("/admin/?q=d_n").text
    assert "ODD_NAME" in page
    assert "Banned</span>" in page
    assert "ODDXNAME" not in page
    assert client.get("/admin/?q=%25!&page=99999999999").status_code == 200
    assert client.get("/admin/accounts/999999").status_code == 404


def test_admin_pages_of_accounts(log_in, database):
    database.add_account("BOSS", gmlevel=3)
    for number in range(55):
        database.add_account(f"MANY{number:02}")
    client = log_in("BOSS")
    first, second = client.get("/admin/?q=many").text, client.get("/admin/?q=many&page=2").text
    assert "Page 1 of 2, 55 accounts" in first
    assert "MANY54" in first and "MANY04" not in first
    assert "MANY04" in second and "MANY54" not in second


@pytest.mark.parametrize(("hours", "length"), [(24, 86400), (0, 0)])
def test_admin_ban_and_unban(log_in, database, hours, length):
    database.add_account("BOSS", gmlevel=3)
    player_id = database.add_account("PLAYER")
    admin, player = log_in("BOSS"), log_in("PLAYER")
    url = f"/admin/accounts/{player_id}"
    admin.post(f"{url}/ban", data={"hours": hours, "reason": "Botting"})
    row = database.run(f"SELECT * FROM {REALMD}.account_banned")[0]
    assert row["unbandate"] - row["bandate"] == length
    assert (row["bannedby"], row["banreason"], row["active"]) == ("BOSS", "Botting", 1)
    assert "Botting" in admin.get(url).text
    assert player.get("/account").status_code == 302

    admin.post(f"{url}/unban")
    log_in("PLAYER")
    # A second ban in the same second must work too.
    admin.post(f"{url}/ban", data={"hours": hours, "reason": "Again"})
    assert "Again" in admin.get(url).text


def test_admin_reset_password_and_expansion(log_in, database):
    database.add_account("BOSS", gmlevel=3)
    player_id = database.add_account("PLAYER")
    admin = log_in("BOSS")
    admin.post(f"/admin/accounts/{player_id}/password", data={"new_password": "different2"})
    log_in("PLAYER", "different2")
    admin.post(f"/admin/accounts/{player_id}/expansion", data={"expansion": 2})
    assert database.account("PLAYER")["expansion"] == 2


@pytest.mark.parametrize("gmlevel", [3, 4])
def test_admin_cannot_manage_equals(log_in, database, gmlevel):
    database.add_account("BOSS", gmlevel=3)
    other_id = database.add_account("OTHER", gmlevel=gmlevel)
    before = database.account("OTHER")
    client = log_in("BOSS")
    url = f"/admin/accounts/{other_id}"
    for action, data in (
        ("ban", {"hours": 0, "reason": "x"}),
        ("unban", {}),
        ("password", {"new_password": "different2"}),
        ("expansion", {"expansion": 2}),
    ):
        assert client.post(f"{url}/{action}", data=data).status_code == 403
    assert database.account("OTHER") == before
    assert "lower rank" in client.get(url).text


# Failures


def test_database_down(server, monkeypatch):
    from dataclasses import replace

    settings = replace(server[0], db_port=1)
    client = create_app(settings, SECRET_KEY="test", TESTING=True).test_client()
    with client.session_transaction() as session:
        session["account_id"] = 1
        session["fingerprint"] = "x"
    response = client.get("/account")
    assert response.status_code == 503
    assert "reached" in response.text
