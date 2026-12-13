#!/bin/sh
# Dagelijkse Garmin-export op een Synology.
# Taakplanner -> Geplande taak -> Door gebruiker gedefinieerd script, dagelijks 08:00:
#   /bin/sh /volume1/garmin-export/nas/run_daily.sh
#
# Verwacht de scripts in ../scripts (zoals in deze repo).
# Volgorde: dag-export -> week-export -> korte pauze -> mail.

SCRIPTS="$(cd "$(dirname "$0")/../scripts" && pwd)" || exit 1
PY="${PYTHON:-/bin/python3}"
LOG="$SCRIPTS/garmin_export.log"

cd "$SCRIPTS" || exit 1
{
  echo "=== $(date '+%Y-%m-%d %H:%M:%S') ==="
  "$PY" garmin_export.py
  "$PY" garmin_export_week.py
  sleep 5
  "$PY" garmin_mail.py
} >> "$LOG" 2>&1
