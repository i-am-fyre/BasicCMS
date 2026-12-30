# BasicCMS

A small website for [MaNGOS](https://www.getmangos.eu) servers. Players create
their game account and look up their characters. Administrators look after the
accounts. It works with all five cores, Zero to Four, and one site can serve
several realms.

## What it does

**For players**

- Create an account that works in the game right away
- Log in, and change the password
- See every character on every realm: level, guild, location, money, time played
- See which realms are up, how many players are on, and how to connect

**For administrators** (accounts with `gmlevel` 3 or higher)

- Search accounts, and see their characters and ban history
- Ban and unban, reset passwords, change the expansion

As in the game, administrators can only change accounts of a lower rank.

## Screenshots

![The home page, with realm status and how to connect](docs/home.webp)

| Create an account | See your characters |
| --- | --- |
| ![The form to create an account](docs/register.webp) | ![A player's characters on several realms](docs/account.webp) |

| Look after accounts | Ban, reset a password, change the expansion |
| --- | --- |
| ![The admin page, with realms and a list of accounts](docs/admin.webp) | ![The admin page of one banned account](docs/admin-account.webp) |

## Set it up

You need Python 3.11 or newer and a MaNGOS login database. This works the same
on Windows and Linux, and nothing has to be compiled.

1. Get the code and install what it needs:

   ```
   git clone https://github.com/i-am-fyre/BasicCMS
   cd BasicCMS
   python -m venv .venv
   ```

   | Windows | Linux |
   | --- | --- |
   | `.venv\Scripts\activate` | `source .venv/bin/activate` |

   ```
   pip install -r requirements.txt
   ```

2. Copy `config.example.ini` to `config.ini` and fill in your database, realms
   and site name. The comments in the file explain each setting.

3. Start it:

   ```
   python main.py
   ```

The site is now at http://localhost:4830.

## Before you open it to the internet

- **Use https.** Put the site behind a web server such as Caddy or nginx, then
  set `https = yes` and `behind_proxy = yes` in `config.ini`. Also set
  `host = 127.0.0.1`, so nobody can go around the web server.
- **Give the site its own database user** with only the rights it needs. Repeat
  the last four lines for each character database.

  ```sql
  CREATE USER 'basiccms'@'localhost' IDENTIFIED BY 'a long password';
  GRANT SELECT, INSERT, UPDATE ON realmd.account TO 'basiccms'@'localhost';
  GRANT SELECT, INSERT, UPDATE ON realmd.account_banned TO 'basiccms'@'localhost';
  GRANT SELECT, INSERT ON realmd.realmcharacters TO 'basiccms'@'localhost';
  GRANT SELECT ON realmd.realmlist TO 'basiccms'@'localhost';
  GRANT SELECT ON realmd.uptime TO 'basiccms'@'localhost';
  GRANT SELECT ON character0.characters TO 'basiccms'@'localhost';
  GRANT SELECT ON character0.guild TO 'basiccms'@'localhost';
  GRANT SELECT ON character0.guild_member TO 'basiccms'@'localhost';
  GRANT SELECT ON character0.guild_rank TO 'basiccms'@'localhost';
  ```

- **Change the passwords of the default accounts** that come with the login
  database, such as `ADMINISTRATOR`. They can log in here too.

## Good to know

- Passwords have 8 to 16 characters, and upper and lower case count as the
  same. The game client sets those limits. The login database stores passwords
  as SHA-1, which is weak, so players shouldn't reuse one from elsewhere.
- A realm counts as online when the site can connect to the address and port in
  `realmlist`. The answer is kept for 30 seconds.
- A ban or a new password takes effect the next time the player logs in to the
  game. It doesn't disconnect someone who is playing.
- One visitor address can create 5 accounts an hour, and can get a password
  wrong 10 times a minute.

## Updating from the old version

1. Save a copy of your `config.ini` first: the file is no longer part of the
   repository, so `git pull` stops or removes it. Put your copy back afterwards.
   The old settings still work, and `config.example.ini` shows the new ones.
2. Run `pip install -r requirements.txt`. The site now uses PyMySQL, so the
   MariaDB development packages aren't needed any more.
3. The number after `character` in `[CharacterDatabases]` is now the realm's id
   in `realmlist`. The order of the lines no longer matters.

## Development

```
pip install -r requirements-dev.txt
ruff check .
python -m pytest
```

The page tests use a real MariaDB or MySQL server, where they create and drop
their own `basiccms_test_*` databases. They are skipped unless you set
`BASICCMS_TEST_DB_USER` and `BASICCMS_TEST_DB_PASSWORD`; see
[tests/conftest.py](tests/conftest.py).
