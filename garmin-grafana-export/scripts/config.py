"""Gedeelde instellingen voor de Garmin-exportscripts.

Alle waarden komen uit omgevingsvariabelen. Lokaal (en op de NAS) zet je die
in `scripts/.env`; zie `.env.example`. python-dotenv is optioneel: is het niet
geïnstalleerd, dan leest dit bestand `.env` zelf in.
"""

from __future__ import annotations

import os
import sys
from datetime import timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent


def _load_env(path: Path) -> None:
    if not path.exists():
        return
    try:
        from dotenv import load_dotenv
        load_dotenv(path)
        return
    except ImportError:
        pass
    for line in path.read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_env(HERE / ".env")


def env(name: str, default: str | None = None, required: bool = False) -> str:
    value = os.environ.get(name, default)
    if required and not value:
        sys.exit(f"Ontbrekende instelling: {name} (zet hem in scripts/.env)")
    return value or ""


# --- InfluxDB 1.x ---
INFLUX_URL = env("INFLUX_URL", "http://localhost:8086")
INFLUX_DB = env("INFLUX_DB", "GarminStats")
INFLUX_USER = env("INFLUX_USER", required=True)
INFLUX_PASS = env("INFLUX_PASS", required=True)

# --- Uitvoer ---
OUTPUT_DIR = Path(env("OUTPUT_DIR", str(HERE / "exports")))

# --- Tijdzone ---
# zoneinfo regelt zomer- én wintertijd. De oude vaste UTC+2 klopte alleen 's zomers.
TZ_NAME = env("TZ_NAME", "Europe/Amsterdam")
try:
    from zoneinfo import ZoneInfo
    LOCAL_TZ = ZoneInfo(TZ_NAME)
except (ImportError, KeyError):  # Python < 3.9 of geen tzdata
    import time
    LOCAL_TZ = timezone(timedelta(seconds=-time.altzone if time.daylight and time.localtime().tm_isdst else -time.timezone))
