#!/usr/bin/env python3
"""Privacy-scan: zoekt naar dingen die niet in een openbare repo horen.

Controleert alle tekstbestanden op:
- IP-adressen (behalve voorbeelden als 192.168.x.x en 127.0.0.1)
- e-mailadressen (behalve noreply-adressen)
- tokens en sleutels (GitHub, JWT/HA-token, Bearer, lange willekeurige codes)
- webhook-ID's, wachtwoorden en inloggegevens in URL's
- MAC-adressen, GPS-coördinaten, telefoon-ID's (notify/device_tracker.mobile_app_...)
- ID's van eigen Home Assistant-integraties (ULID, hardcoded config_entry) en batterij-serienummers in entiteit-ID's
- e-mailadressen in de git-geschiedenis (auteur en committer van elke commit)
- alles hierboven ook in de INHOUD van oude commits (wat ooit is toegevoegd blijft in git staan)

Eigen woorden blokkeren (namen, straat, kamers) zonder ze in de repo te zetten:
zet ze in de omgevingsvariabele PRIVACY_DENYLIST (komma-gescheiden), lokaal
of als GitHub Actions-secret. Of in het bestand .privacy-denylist (staat in
.gitignore), één woord per regel.

Een regel die je zelf gecontroleerd hebt, markeer je met het commentaar "privacy: ok".

Gebruik: python tools/privacy_scan.py   (exitcode 1 bij een vondst)
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKIP_DIRS = {".git", "__pycache__", ".venv", "node_modules"}
SKIP_FILES = {"privacy_scan.py", "LICENSE"}
TEXT_EXT = {".py", ".js", ".yaml", ".yml", ".md", ".txt", ".sh", ".json", ".example", ".env", ""}

PLACEHOLDER = re.compile(r"<REDACTED>|JOUW|jouw|voorbeeld|example|dummy|x\.x|\$\{|\{\{", re.IGNORECASE)

CHECKS = [
    ("IP-adres", re.compile(r"\b(?!127\.0\.0\.1\b|0\.0\.0\.0\b)(?:\d{1,3}\.){3}\d{1,3}\b")),
    ("e-mailadres", re.compile(r"\b[\w.+-]+@(?!users\.noreply\.github\.com)(?!example\.)[\w-]+\.[a-z]{2,}\b", re.IGNORECASE)),
    ("GitHub-token", re.compile(r"\b(?:github_pat_[A-Za-z0-9_]{20,}|gh[pousr]_[A-Za-z0-9]{20,})")),
    ("JWT / HA-token", re.compile(r"\beyJ[A-Za-z0-9_-]{20,}\.[A-Za-z0-9_-]{10,}")),
    ("Bearer-token", re.compile(r"Bearer\s+[A-Za-z0-9._-]{16,}")),
    ("inlog in URL", re.compile(r"[a-z][a-z0-9+.-]*://(?!x-access-token:)[^/\s:@\"']+:[^/\s@\"']+@", re.IGNORECASE)),
    ("webhook-ID", re.compile(r"webhook_id\s*[:=]\s*['\"]?(?!<REDACTED>)[A-Za-z0-9_-]{12,}")),
    ("wachtwoord", re.compile(r"(?:password|passwd|wachtwoord|api_?key|secret)\s*[:=]\s*['\"]?[^\s'\"#!$<{]{6,}", re.IGNORECASE)),
    ("MAC-adres", re.compile(r"\b(?:[0-9a-f]{2}:){5}[0-9a-f]{2}\b", re.IGNORECASE)),
    ("GPS-coördinaat", re.compile(r"(?:latitude|longitude)\s*[:=]\s*-?\d{1,3}\.\d{3,}", re.IGNORECASE)),
    ("telefoon-ID", re.compile(r"(?:notify|device_tracker)\.mobile_app_(?!jouw_telefoon)[a-z0-9_]+")),
    ("HA config_entry", re.compile(r"config_entry\s*[:=]\s*['\"]?(?!<REDACTED>|!secret\b)[A-Za-z0-9_-]{12,}")),
    ("HA-ID (ULID)", re.compile(r"\b[0-7][0-9A-HJKMNP-TV-Z]{25}\b")),
    ("Anker serienummer-ID", re.compile(r"anker_solix_[a-z0-9_]*_\d{3,}_")),
    ("lange willekeurige code", re.compile(r"\b(?=[A-Za-z0-9]*\d)(?=[A-Za-z0-9]*[A-Z])(?=[A-Za-z0-9]*[a-z])[A-Za-z0-9]{28,}\b")),
]


def denylist() -> list[str]:
    words = [w.strip() for w in os.environ.get("PRIVACY_DENYLIST", "").split(",")]
    f = ROOT / ".privacy-denylist"
    if f.exists():
        words += [w.strip() for w in f.read_text(encoding="utf-8").splitlines()]
    return [w for w in words if w and not w.startswith("#")]


def files():
    for p in ROOT.rglob("*"):
        if p.is_file() and not (set(p.relative_to(ROOT).parts) & SKIP_DIRS):
            if p.name in SKIP_FILES or p.name == ".privacy-denylist":
                continue
            if p.suffix in TEXT_EXT or p.name.startswith("."):
                yield p


def history_emails() -> list[str]:
    """Alle e-mailadressen uit de commits die geen GitHub-noreply-adres zijn."""
    try:
        out = subprocess.run(
            ["git", "-C", str(ROOT), "log", "--all", "--format=%h %ae%n%h %ce"],
            capture_output=True, text=True, check=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        print("Let op: git-geschiedenis niet gecontroleerd (geen git-repo).")
        return []
    bad = set()
    for line in out.splitlines():
        sha, _, mail = line.partition(" ")
        if mail and not (mail.endswith("@users.noreply.github.com") or mail == "noreply@github.com"):
            bad.add(f"commit {sha}: e-mailadres in de git-geschiedenis")
    return sorted(bad)


def history_content(deny_re) -> list[str]:
    """Alle regels die ooit in een commit zijn toegevoegd, op dezelfde punten controleren."""
    try:
        out = subprocess.run(
            ["git", "-C", str(ROOT), "log", "--all", "-p", "--no-color", "--format=@@COMMIT %h"],
            capture_output=True, text=True, check=True,
        ).stdout
    except (OSError, subprocess.CalledProcessError):
        return []
    found, sha, fname = set(), "?", ""
    for line in out.splitlines():
        if line.startswith("@@COMMIT "):
            sha = line.split()[1]
        elif line.startswith("diff --git "):
            fname = line.rsplit(" b/", 1)[-1]
        elif line.startswith("+") and not line.startswith("+++"):
            if Path(fname).name in SKIP_FILES or "privacy: ok" in line:
                continue
            for name, rx in CHECKS:
                if any(not PLACEHOLDER.search(m.group(0)) for m in rx.finditer(line)):
                    found.add(f"commit {sha} ({fname}): {name} in de geschiedenis")
            if deny_re and deny_re.search(line):
                found.add(f"commit {sha} ({fname}): woord van de denylist in de geschiedenis")
    return sorted(found)


def main() -> int:
    deny = denylist()
    deny_re = re.compile(r"\b(" + "|".join(map(re.escape, deny)) + r")\b", re.IGNORECASE) if deny else None
    found = 0
    for p in files():
        try:
            lines = p.read_text(encoding="utf-8").splitlines()
        except UnicodeDecodeError:
            continue
        rel = p.relative_to(ROOT)
        for n, line in enumerate(lines, 1):
            if "privacy: ok" in line:  # handmatig gecontroleerde regel
                continue
            for name, rx in CHECKS:
                for m in rx.finditer(line):
                    if PLACEHOLDER.search(m.group(0)):
                        continue
                    print(f"{rel}:{n}: {name}: {m.group(0)[:60]}")
                    found += 1
            if deny_re and (m := deny_re.search(line)):
                print(f"{rel}:{n}: woord van de denylist: {m.group(0)}")
                found += 1
    for msg in history_emails() + history_content(deny_re):
        print(msg)  # de gevonden waarde zelf niet tonen: de CI-log is openbaar
        found += 1
    if found:
        print(f"\n{found} mogelijke privacy-lek(ken) gevonden. Niet publiceren voordat dit is opgelost.")
        return 1
    print(f"Privacy-scan: niets gevonden ({len(deny)} eigen woorden gecontroleerd).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
