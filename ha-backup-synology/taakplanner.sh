#!/bin/sh
# Synology Taakplanner -> Geplande taak -> Door gebruiker gedefinieerd script
# Gebruiker: root, dagelijks 03:15. Pas het pad aan naar jouw map.
# Bouwt eerst opnieuw (snel als er niets veranderd is) en draait dan de backup.
cd /volume1/docker/homelab-backup || exit 1
LOG=/volume1/docker/homelab-backup/backup.log
echo "=== $(date '+%F %T') ===" >> "$LOG"
docker compose build >> "$LOG" 2>&1 || exit 1
docker compose run --rm --name homelab-backup-run homelab-backup >> "$LOG" 2>&1
