"""Load lab settings from the .env file in the repository root (no third-party package needed).

Rules, in the order of the twelve-factor approach:
  1. A variable that is already set in the real environment always wins over the file.
  2. The file is read from <repository>/.env only. It is never created, printed or logged here.
  3. A missing password is an error. There is deliberately no default password.
"""
import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
ENV_FILE = os.path.join(ROOT, ".env")


def _parse(text):
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        yield key, value


def load(path=ENV_FILE):
    """Copy the settings of the .env file into os.environ (existing variables are kept)."""
    if not os.path.isfile(path):
        return False
    if os.name == "posix" and (os.stat(path).st_mode & 0o077):
        print("WARNING: %s is readable by other users. Run: chmod 600 .env" % path, file=sys.stderr)
    with open(path, encoding="utf-8") as handle:
        for key, value in _parse(handle.read()):
            os.environ.setdefault(key, value)
    return True


def pg_settings(database=None):
    """Return the connection settings as a dictionary with the keys host, port, user, password, dbname."""
    load()
    host = os.environ.get("PGHOST", "localhost")
    password = os.environ.get("PGPASSWORD", "")
    on_unix_socket = host.startswith("/")
    if not password and not on_unix_socket:
        sys.exit("No database password is set. Create your private settings file first:\n"
                 "    python tools/make_env.py\n"
                 "then start the database with:  docker compose up -d")
    return {
        "host": host,
        "port": int(os.environ.get("PGPORT", "5444")),
        "user": os.environ.get("PGUSER", "student"),
        "password": password or None,
        "dbname": database or os.environ.get("PGDATABASE", "soko_lab"),
    }


def pg_params(database=None):
    """The same settings in the key names that psycopg2 uses (for the legacy scripts)."""
    s = pg_settings(database)
    return {"host": s["host"], "port": str(s["port"]), "user": s["user"],
            "password": s["password"], "database": s["dbname"]}
