#!/usr/bin/env python3
"""
make_env.py - create your private .env file with random passwords.

    python tools/make_env.py            create .env (stops if it already exists)
    python tools/make_env.py --force    replace an existing .env (the database volume keeps the OLD
                                        password, so also run:  docker compose down -v)
    python tools/make_env.py --check    check .env without printing any secret

The passwords are produced using the secrets module (cryptographically secure). On Linux and macOS
the file is created with mode 600 (only you can read it). On Windows the file stays in your own
user profile folder; do not place the repository in a shared folder.
"""
import os
import secrets
import stat
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
TEMPLATE = os.path.join(ROOT, ".env.example")
TARGET = os.path.join(ROOT, ".env")
ALPHABET = "abcdefghijkmnopqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"   # no look-alike characters, no shell or URL specials


def new_password(length=24):
    return "".join(secrets.choice(ALPHABET) for _ in range(length))


def build():
    with open(TEMPLATE, encoding="utf-8") as handle:
        lines = handle.read().splitlines()
    db_password = new_password()
    out = []
    for line in lines:
        if line.startswith("POSTGRES_PASSWORD="):
            line = "POSTGRES_PASSWORD=" + db_password
        elif line.startswith("PGPASSWORD="):
            line = "PGPASSWORD=" + db_password
        elif line.startswith("PGADMIN_PASSWORD="):
            line = "PGADMIN_PASSWORD=" + new_password()
        out.append(line)
    return "\n".join(out) + "\n"


def check():
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from envload import _parse
    if not os.path.isfile(TARGET):
        print("FAIL  .env does not exist. Run: python tools/make_env.py")
        return 1
    with open(TARGET, encoding="utf-8") as handle:
        values = dict(_parse(handle.read()))
    problems = []
    for key in ("POSTGRES_PASSWORD", "PGPASSWORD", "PGADMIN_PASSWORD"):
        v = values.get(key, "")
        if not v or v.startswith("__"):
            problems.append(key + " is empty or still a placeholder")
        elif len(v) < 16:
            problems.append(key + " is shorter than 16 characters")
        elif v.lower() in ("student", "password", "postgres"):
            problems.append(key + " is a well-known password")
    if values.get("POSTGRES_PASSWORD") != values.get("PGPASSWORD"):
        problems.append("PGPASSWORD differs from POSTGRES_PASSWORD (the tools would be refused)")
    if os.name == "posix" and (os.stat(TARGET).st_mode & 0o077):
        problems.append("file mode is not 600 (run: chmod 600 .env)")
    for p in problems:
        print("FAIL ", p)
    if not problems:
        print("OK    .env looks sound (passwords not shown)")
    return 1 if problems else 0


def main():
    if "--check" in sys.argv:
        return check()
    if os.path.exists(TARGET) and "--force" not in sys.argv:
        print(".env already exists, so it was not changed. Use --force to replace it.")
        return 1
    text = build()
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
    fd = os.open(TARGET, flags, stat.S_IRUSR | stat.S_IWUSR)        # created as 600 from the start
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
    print("Created .env with new random passwords (not displayed).")
    print("Next:  docker compose up -d")
    return 0


if __name__ == "__main__":
    sys.exit(main())
