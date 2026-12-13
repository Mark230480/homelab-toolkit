# Garmin → InfluxDB → Grafana, met een dagelijkse export

Je Garmin-gezondheids- en trainingsdata op je eigen NAS: in een database (InfluxDB), in mooie grafieken (Grafana), en elke ochtend als CSV in je mail. Handig om je herstel en trainingsbelasting bij te houden, of om de data aan een AI-coach te geven.

```
Garmin Connect ──► garmin-fetch-data ──► InfluxDB 1.8 ──► Grafana :3000
                                              │
                                              └──► scripts/garmin_export*.py ──► CSV ──► mail
```

## Onderdelen

| Map / bestand | Doel |
|---|---|
| `stack/docker-compose.yml` | InfluxDB 1.8 + [garmin-fetch-data](https://github.com/arpanghosh8453/garmin-grafana) + Grafana |
| `scripts/garmin_export.py` | Eén CSV-regel voor vandaag: 26 metrics |
| `scripts/garmin_export_week.py` | Zeven regels, één per dag, in lokale tijd |
| `scripts/garmin_mail.py` | Mailt de dag- en week-CSV via Gmail (app-wachtwoord) |
| `scripts/config.py`, `influx.py` | Instellingen uit `.env`, InfluxQL-helper |
| `nas/run_daily.sh` | Voor de Synology Taakplanner: export, weekexport en mail |

**Metrics:** rust-, min-, max- en laatste hartslag, stappen, afstand, verdiepingen, actieve kcal, intensiteitsminuten, stress, Body Battery, HRV (laatste en nacht), ademhaling, SpO2, slaap (score, duur, diep/REM/licht), VO2max (lopen en fiets), fitness-leeftijd en gewicht. Kolomnamen zijn Nederlands.

## Installatie op een Synology

### 1. De stack
```bash
cd /volume1/docker/garmin-grafana       # map naar keuze
cp .env.example .env                    # invullen
docker compose up -d
```
Bij de eerste start logt garmin-fetch-data eenmalig in bij Garmin (met MFA). Daarna gebruikt hij de opgeslagen tokens in `garminconnect-tokens/`. **Die map nooit delen of committen.** Grafana: `http://<nas>:3000`, dashboard importeren uit het garmin-grafana-project.

### 2. De exportscripts
```bash
cd scripts
cp .env.example .env                    # InfluxDB, OUTPUT_DIR, mail
pip install -r requirements.txt
python3 garmin_export.py && python3 garmin_export_week.py
```

### 3. Dagelijks
Taakplanner → Geplande taak → Door gebruiker gedefinieerd script, dagelijks 08:00:
```
/bin/sh /volume1/garmin-export/nas/run_daily.sh
```
(`run_daily.sh` verwacht de scripts in `../scripts`, zoals in deze repo. Zet de map `garmin-grafana-export` bijvoorbeeld in `/volume1/garmin-export`.)

## Lessen uit de praktijk

- **Tijdzone:** gebruik `zoneinfo`, geen vaste `UTC+2`. Die klopt alleen in de zomer.
- **`last()` met een venster:** Garmin synchroniseert niet altijd op tijd. Gebruik 2 dagen, en 7 dagen voor VO2max en gewicht.
- **Faal per metric, niet per script:** één kapotte query mag de rest niet tegenhouden.
- **Geen geheimen in code:** alles via `.env`.
- **Je eigen data is gevoelig:** commit nooit CSV-exports of de database (`.gitignore` regelt dat).
