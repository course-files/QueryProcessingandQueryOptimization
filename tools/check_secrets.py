#!/usr/bin/env python3
"""
check_secrets.py - look for passwords and keys that should not be committed.

    python tools/check_secrets.py            scan the repository (exit code 1 if something is found)

It reports (without printing the secret itself):
  * a literal value assigned to a password, secret, token or key name in code, YAML, SQL or Markdown,
  * a private-key header,
  * any value copied from your own .env file that appears in another file,
  * a missing .gitignore rule for .env.
Values that are clearly placeholders ($VARIABLE, ${VARIABLE}, CHANGE_ME..., __GENERATE__, os.environ...) pass.
Run it before every commit, and in the repository's continuous-integration job.
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from envload import ROOT, _parse          # noqa: E402

SKIP_DIRS = {".git", ".venv", "data", "__pycache__", "node_modules"}
TEXT_EXT = {".py", ".sql", ".md", ".yml", ".yaml", ".sh", ".json", ".txt", ".conf", ".example", ".cfg", ".ini", ".toml", ".env"}
ASSIGN = re.compile(r"""(?ix)
    (?P<name>\b[A-Za-z0-9_]*?(?:password|passwd|secret|token|api[_-]?key))\b
    ["']?\s*[:=]\s*(?P<quote>["']?)(?P<value>[^\s"',#)]+)""")
PLACEHOLDER = re.compile(r"""(?ix)^(\$\{?\w|__|change_me|changeme|<|\.\.\.|\*+$|none$|null$|true$|false$|os\.|args\.|env|""$|\{|\[|\(|%s|%\()""")
PRIVATE_KEY = re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")


def iter_files():
    for base, dirs, files in os.walk(ROOT):
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        for name in files:
            path = os.path.join(base, name)
            if name == ".env":
                continue
            if os.path.splitext(name)[1].lower() in TEXT_EXT or name in (".env.example", ".gitignore"):
                yield path


def main():
    findings = []
    own = {}
    env_path = os.path.join(ROOT, ".env")
    if os.path.isfile(env_path):
        with open(env_path, encoding="utf-8") as handle:
            own = {k: v for k, v in _parse(handle.read()) if "PASSWORD" in k and len(v) >= 12}
    for path in iter_files():
        rel = os.path.relpath(path, ROOT)
        try:
            text = open(path, encoding="utf-8", errors="strict").read()
        except (UnicodeDecodeError, OSError):
            continue
        if PRIVATE_KEY.search(text):
            findings.append((rel, 0, "private key header"))
        for key, value in own.items():
            if value in text:
                findings.append((rel, 0, "contains the value of %s from your .env" % key))
        for number, line in enumerate(text.splitlines(), 1):
            for m in ASSIGN.finditer(line):
                value = m.group("value")
                if PLACEHOLDER.match(value) or len(value) < 4:
                    continue
                if path.endswith(".py") and not m.group("quote"):
                    continue            # in code, only a quoted literal is a hard-coded secret
                findings.append((rel, number, "literal value for '%s'" % m.group("name")))
    gi = os.path.join(ROOT, ".gitignore")
    if not os.path.isfile(gi) or "/.env" not in open(gi, encoding="utf-8").read():
        findings.append((".gitignore", 0, "no rule that ignores /.env"))
    for rel, number, message in sorted(set(findings)):
        print("FOUND %s:%s  %s" % (rel, number or "", message))
    if not findings:
        print("OK    no literal secrets found")
    return 1 if findings else 0


if __name__ == "__main__":
    sys.exit(main())
