"""Names and pictures for the ids stored in the game databases."""

import csv
from functools import cache
from pathlib import Path

EXPANSIONS = {
    0: "Classic",
    1: "The Burning Crusade",
    2: "Wrath of the Lich King",
    3: "Cataclysm",
    4: "Mists of Pandaria",
}

# The newest client build of each expansion.
_LAST_BUILDS = ((6141, 0), (8606, 1), (12340, 2), (15595, 3), (18414, 4))

# id: (name, picture, faction)
RACES = {
    1: ("Human", "human", "alliance"),
    2: ("Orc", "orc", "horde"),
    3: ("Dwarf", "dwarf", "alliance"),
    4: ("Night Elf", "nightelf", "alliance"),
    5: ("Undead", "undead", "horde"),
    6: ("Tauren", "tauren", "horde"),
    7: ("Gnome", "gnome", "alliance"),
    8: ("Troll", "troll", "horde"),
    9: ("Goblin", "goblin", "horde"),
    10: ("Blood Elf", "bloodelf", "horde"),
    11: ("Draenei", "draenei", "alliance"),
    22: ("Worgen", "worgen", "alliance"),
    24: ("Pandaren", "pandaren", "neutral"),
    25: ("Pandaren", "pandaren", "alliance"),
    26: ("Pandaren", "pandaren", "horde"),
}

# id: (name, picture)
CLASSES = {
    1: ("Warrior", "warrior"),
    2: ("Paladin", "paladin"),
    3: ("Hunter", "hunter"),
    4: ("Rogue", "rogue"),
    5: ("Priest", "priest"),
    6: ("Death Knight", "deathknight"),
    7: ("Shaman", "shaman"),
    8: ("Mage", "mage"),
    9: ("Warlock", "warlock"),
    10: ("Monk", "monk"),
    11: ("Druid", "druid"),
}

ACCOUNT_LEVELS = {0: "Player", 1: "Moderator", 2: "Game Master", 3: "Administrator", 4: "Console"}


@cache
def _zones():
    path = Path(__file__).parent / "data" / "areas.csv"
    with open(path, encoding="utf-8-sig", newline="") as handle:
        rows = csv.reader(handle)
        next(rows)
        # The header row is one column off: the name is in column 13.
        return {int(row[0]): row[13] for row in rows}


def zone_name(zone_id):
    return _zones().get(zone_id, "Unknown")


def describe_character(row):
    """Adds names and pictures to a row from the characters table."""
    race, race_image, faction = RACES.get(row["race"], ("Unknown", None, "neutral"))
    class_name, class_image = CLASSES.get(row["class"], ("Unknown", None))
    gender = "female" if row["gender"] == 1 else "male"
    prefix = "img/Ui-charactercreate"
    return {
        **row,
        "race_name": race,
        "race_image": race_image and f"{prefix}-races_{race_image}-{gender}.webp",
        "class_name": class_name,
        "class_image": class_image and f"{prefix}-classes_{class_image}.webp",
        "faction": faction,
        "zone_name": zone_name(row["zone"]),
    }


def expansion_from_builds(builds):
    """The expansion name for a realmlist.realmbuilds value such as '5875 6005'."""
    numbers = [int(build) for build in (builds or "").split() if build.isdigit()]
    if numbers:
        for last_build, expansion in _LAST_BUILDS:
            if max(numbers) <= last_build:
                return EXPANSIONS[expansion]
    return ""


def duration(seconds):
    """Shortens a number of seconds to its two largest units, like '3d 4h'."""
    minutes = max(int(seconds or 0), 0) // 60
    days, minutes = divmod(minutes, 24 * 60)
    hours, minutes = divmod(minutes, 60)
    if days:
        return f"{days}d {hours}h"
    if hours:
        return f"{hours}h {minutes}m"
    return f"{minutes}m"
