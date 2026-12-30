"""Tests that need no database."""

import pytest

from basiccms import accounts, gamedata
from basiccms.config import ConfigError, load_secret_key, load_settings
from basiccms.site import _safe_next

CONFIG = """
# The old file indented its options.
[Database]
    host=localhost
    user = mangos
    password=50%off%(x)s

[RealmDatabase]
realmd = realmd
[CharacterDatabases]
character1 = character0
character3 = characters-classic
"""


def write(tmp_path, text):
    path = tmp_path / "config.ini"
    path.write_text(text, encoding="utf-8")
    return path


def test_config_from_the_old_version_loads(tmp_path):
    settings = load_settings(write(tmp_path, CONFIG + "[WorldDatabases]\nworld1=mangos0\n"))
    assert settings.db_password == "50%off%(x)s"
    assert settings.character_dbs == {1: "character0", 3: "characters-classic"}
    assert settings.port == 4830


@pytest.mark.parametrize(
    "text",
    [
        CONFIG.replace("= realmd", "= realmd`; DROP"),
        CONFIG.replace("character1", "character"),
        CONFIG.replace("user = mangos", ""),
        CONFIG + "[Registration]\nexpansions = 0, 9\n",
        CONFIG + "[Registration]\nexpansions = all\n",
        "nonsense",
    ],
)
def test_bad_config_is_refused(tmp_path, text):
    with pytest.raises(ConfigError):
        load_settings(write(tmp_path, text))


def test_missing_config_says_what_to_do(tmp_path):
    with pytest.raises(ConfigError, match=r"config\.example\.ini"):
        load_settings(tmp_path / "config.ini")


def test_secret_key_is_kept(tmp_path, monkeypatch):
    monkeypatch.delenv("BASICCMS_SECRET_KEY", raising=False)
    key = load_secret_key(tmp_path)
    assert len(key) == 64
    assert load_secret_key(tmp_path) == key


def test_password_hash_matches_the_game():
    # The default ADMINISTRATOR account in realmdLoadDB.sql.
    expected = "a34b29541b87b7e4823683ce6c7bf6ae68beaaac"
    assert accounts.password_hash("administrator", "Administrator").lower() == expected


def test_only_plain_letters_are_uppercased():
    assert accounts.game_upper("aZ1éß") == "AZ1éß"


@pytest.mark.parametrize("password", ["short", "x" * 17, "has a space", "pässword1", "tab\tpass1"])
def test_bad_passwords(password):
    with pytest.raises(accounts.AccountError):
        accounts.validate_password(password)


def test_zone_names():
    assert gamedata.zone_name(12) == "Elwynn Forest"
    assert gamedata.zone_name(999999) == "Unknown"


def test_every_race_and_class_has_pictures(tmp_path):
    folder = gamedata.Path(gamedata.__file__).parent / "static"
    for race in gamedata.RACES:
        for gender in (0, 1):
            row = {"race": race, "class": 1, "gender": gender, "zone": 1}
            assert (folder / gamedata.describe_character(row)["race_image"]).is_file()
    for class_ in gamedata.CLASSES:
        row = {"race": 1, "class": class_, "gender": 0, "zone": 1}
        assert (folder / gamedata.describe_character(row)["class_image"]).is_file()


@pytest.mark.parametrize(
    ("builds", "name"),
    [
        ("5875 6005 6141 ", "Classic"),
        ("8606", "The Burning Crusade"),
        ("12340", "Wrath of the Lich King"),
        ("15595", "Cataclysm"),
        ("18414", "Mists of Pandaria"),
        ("", ""),
        ("99999", ""),
    ],
)
def test_expansion_from_builds(builds, name):
    assert gamedata.expansion_from_builds(builds) == name


@pytest.mark.parametrize(
    ("seconds", "text"), [(None, "0m"), (59, "0m"), (3700, "1h 1m"), (90000, "1d 1h")]
)
def test_duration(seconds, text):
    assert gamedata.duration(seconds) == text


@pytest.mark.parametrize(
    ("target", "safe"),
    [
        ("/admin/", True),
        ("//evil.example", False),
        ("/\\evil.example", False),
        ("/\t/evil.example", False),
        ("https://evil.example", False),
        ("", False),
        (None, False),
    ],
)
def test_redirects_stay_on_the_site(target, safe):
    assert (_safe_next(target) == target and bool(target)) is safe
