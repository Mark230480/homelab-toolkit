#!/usr/bin/env python3
"""Mailt de nieuwste dag-CSV én de week-CSV als bijlagen via Gmail (SMTP).

Gebruik een Gmail-app-wachtwoord (Google-account → Beveiliging →
App-wachtwoorden), niet je gewone wachtwoord. Zet het in scripts/.env.
"""
import smtplib
import sys
from datetime import datetime
from email import encoders
from email.mime.base import MIMEBase
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

from config import LOCAL_TZ, OUTPUT_DIR, env

SMTP_SERVER = env("SMTP_SERVER", "smtp.gmail.com")
SMTP_PORT = int(env("SMTP_PORT", "587"))
MAIL_FROM = env("MAIL_FROM", required=True)
MAIL_TO = env("MAIL_TO", required=True)
SMTP_APP_PASSWORD = env("SMTP_APP_PASSWORD", required=True)

CSV_PATTERNS = ["garmin_export_[0-9]*.csv", "garmin_export_week*.csv"]


def nieuwste(patroon: str):
    bestanden = sorted(OUTPUT_DIR.glob(patroon), key=lambda p: p.stat().st_mtime, reverse=True)
    return bestanden[0] if bestanden else None


def main() -> None:
    bijlagen = [p for p in (nieuwste(pat) for pat in CSV_PATTERNS) if p]
    if not bijlagen:
        print("Geen CSV gevonden om te mailen.", file=sys.stderr)
        sys.exit(1)

    msg = MIMEMultipart()
    msg["From"] = MAIL_FROM
    msg["To"] = MAIL_TO
    msg["Subject"] = "Garmin export " + datetime.now(LOCAL_TZ).strftime("%Y-%m-%d")
    msg.attach(MIMEText(
        "Hier is je dagelijkse Garmin health-export plus je weekoverzicht.\n"
        "Groet, je Synology NAS", "plain"))

    for csv_pad in bijlagen:
        part = MIMEBase("application", "octet-stream")
        part.set_payload(csv_pad.read_bytes())
        encoders.encode_base64(part)
        part.add_header("Content-Disposition", "attachment", filename=csv_pad.name)
        msg.attach(part)

    with smtplib.SMTP(SMTP_SERVER, SMTP_PORT) as server:
        server.starttls()
        server.login(MAIL_FROM, SMTP_APP_PASSWORD)
        server.send_message(msg)

    print(f"Mail verstuurd met {len(bijlagen)} bijlage(n): {', '.join(p.name for p in bijlagen)}")


if __name__ == "__main__":
    main()
