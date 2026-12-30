"""Reads and checks config.ini."""

import configparser
import os
import re
import secrets
from dataclasses import dataclass, field
from pathlib import Path

from .gamedata import EXPANSIONS


class ConfigError(Exception):
    """The configuration is missing or invalid."""


@dataclass
class Settings:
    db_host: str = "127.0.0.1"
    db_port: int = 3306
    db_user: str = ""
    db_password: str = ""
    realmd: str = "realmd"
    character_dbs: dict[int, str] = field(default_factory=dict)
    site_name: str = "MaNGOS"
    tagline: str = ""
    realmlist: str = ""
    discord: str = ""
    registration: bool = True
    expansions: list[int] = field(default_factory=lambda: list(EXPANSIONS))
    host: str = "0.0.0.0"
    port: int = 4830
    https: bool = False
    behind_proxy: bool = False


def _database_name(value, option):
    # Database names can't be passed as query parameters, so only accept
    # names that are safe to put between backticks.
    if not re.fullmatch(r"[A-Za-z0-9_$-]{1,64}", value):
        raise ConfigError(f"{option}: '{value}' is not a valid database name.")
    return value


def load_settings(path):
    path = Path(path)
    # No interpolation: a % in a password is just a %.
    parser = configparser.ConfigParser(interpolation=None)
    try:
        with open(path, encoding="utf-8-sig") as handle:
            parser.read_file(handle)
    except FileNotFoundError:
        raise ConfigError(
            f"{path} not found. Copy config.example.ini to config.ini and edit it."
        ) from None
    except (configparser.Error, UnicodeDecodeError) as error:
        raise ConfigError(f"{path}: {error}") from error

    try:
        character_dbs = {}
        if parser.has_section("CharacterDatabases"):
            for key, name in parser.items("CharacterDatabases"):
                match = re.fullmatch(r"[a-z_]+(\d+)", key)
                if not match:
                    raise ConfigError(
                        f"[CharacterDatabases] {key}: the name must end in a realm id, "
                        "like character1."
                    )
                character_dbs[int(match[1])] = _database_name(name, key)

        expansions = [
            int(value)
            for value in parser.get("Registration", "expansions", fallback="0, 1, 2, 3, 4").split(
                ","
            )
            if value.strip()
        ]
        if not expansions or any(value not in EXPANSIONS for value in expansions):
            raise ConfigError(
                "[Registration] expansions: use numbers from 0 to "
                f"{max(EXPANSIONS)}, separated by commas."
            )

        return Settings(
            db_host=parser.get("Database", "host"),
            db_port=parser.getint("Database", "port", fallback=3306),
            db_user=parser.get("Database", "user"),
            db_password=parser.get("Database", "password"),
            realmd=_database_name(parser.get("RealmDatabase", "realmd"), "realmd"),
            character_dbs=character_dbs,
            site_name=parser.get("Site", "name", fallback="MaNGOS"),
            tagline=parser.get("Site", "tagline", fallback=""),
            realmlist=parser.get("Site", "realmlist", fallback=""),
            discord=parser.get("Site", "discord", fallback=""),
            registration=parser.getboolean("Registration", "enabled", fallback=True),
            expansions=expansions,
            host=parser.get("Server", "host", fallback="0.0.0.0"),
            port=parser.getint("Server", "port", fallback=4830),
            https=parser.getboolean("Server", "https", fallback=False),
            behind_proxy=parser.getboolean("Server", "behind_proxy", fallback=False),
        )
    except (configparser.Error, ValueError) as error:
        raise ConfigError(f"{path}: {error}") from error


def load_secret_key(folder):
    """Returns the key that signs sessions, creating it on first use.

    It is kept in a file so that players stay logged in across restarts.
    """
    if key := os.environ.get("BASICCMS_SECRET_KEY"):
        return key

    path = Path(folder) / ".secret_key"
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        key = path.read_text(encoding="ascii").strip()
        if len(key) < 32:
            raise ConfigError(f"{path} is damaged. Delete it to get a new key.") from None
        return key
    key = secrets.token_hex(32)
    with os.fdopen(descriptor, "w", encoding="ascii") as handle:
        handle.write(key)
    return key
