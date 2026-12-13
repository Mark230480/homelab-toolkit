#!/usr/bin/env python3
"""Wekelijkse export: één CSV-regel per dag over de laatste 7 dagen.

Per measurement één query met GROUP BY time(1d) in de lokale tijdzone, zodat
dagen netjes op middernacht Amsterdam-tijd beginnen. Intraday-reeksen
(hartslag, stress, HRV, ademhaling) worden gemiddeld; dagtotalen met last().
"""
import csv
import sys
from datetime import datetime

import requests
from config import LOCAL_TZ, OUTPUT_DIR, TZ_NAME
from influx import run_query

OUTPUT_FILE = "garmin_export_week.csv"

QUERIES = [
    ("DailyStats", (
     'last("restingHeartRate") AS rusthartslag, '
     'last("maxHeartRate") AS max_hartslag_dag, '
     'last("minHeartRate") AS min_hartslag_dag, '
     'last("totalSteps") AS stappen, '
     'last("totalDistanceMeters") AS afstand_m, '
     'last("floorsAscended") AS verdiepingen, '
     'last("activeKilocalories") AS actieve_kcal, '
     'last("moderateIntensityMinutes") AS matige_min, '
     'last("vigorousIntensityMinutes") AS intensieve_min, '
     'last("highStressDuration")/60 AS hoge_stress_min, '
     'last("averageSpo2") AS spo2_gem')),
    ("HeartRateIntraday", 'mean("HeartRate") AS avg_hartslag'),
    ("StressIntraday", 'mean("stressLevel") AS stress_gem'),
    ("BodyBatteryIntraday", 'last("BodyBatteryLevel") AS body_battery'),
    ("HRV_Intraday", 'mean("hrvValue") AS hrv_gem'),
    ("BreathingRateIntraday", 'mean("BreathingRate") AS ademhaling_gem'),
    ("SleepSummary", (
     'last("sleepScore") AS slaap_score, '
     'last("sleepTimeSeconds")/60 AS slaap_duur_min, '
     'last("deepSleepSeconds")/60 AS diepe_slaap_min, '
     'last("remSleepSeconds")/60 AS rem_slaap_min, '
     'last("lightSleepSeconds")/60 AS lichte_slaap_min, '
     'last("avgOvernightHrv") AS hrv_nacht')),
    ("VO2_Max", (
     'last("VO2_max_value") AS vo2max_lopen, '
     'last("VO2_max_value_cycling") AS vo2max_fiets')),
    ("FitnessAge", 'last("fitnessAge") AS fitness_age'),
    ("BodyComposition", 'last("weight")/1000 AS gewicht_kg'),
]

FIELDNAMES = [
    "datum", "rusthartslag", "max_hartslag_dag", "min_hartslag_dag",
    "avg_hartslag", "stappen", "afstand_m", "verdiepingen",
    "actieve_kcal", "matige_min", "intensieve_min", "stress_gem",
    "hoge_stress_min", "body_battery", "hrv_gem", "ademhaling_gem",
    "spo2_gem", "slaap_score", "slaap_duur_min", "diepe_slaap_min",
    "rem_slaap_min", "lichte_slaap_min", "hrv_nacht",
    "vo2max_lopen", "vo2max_fiets", "fitness_age", "gewicht_kg",
]


def epoch_naar_datum(epoch_s: int) -> str:
    return datetime.fromtimestamp(epoch_s, LOCAL_TZ).strftime("%Y-%m-%d")


def main() -> None:
    per_dag: dict[str, dict] = {}

    for measurement, select_expr in QUERIES:
        query = (f'SELECT {select_expr} FROM "{measurement}" '
                 f"WHERE time >= now() - 8d GROUP BY time(1d) tz('{TZ_NAME}')")
        try:
            res = run_query(query)["results"][0]
            if "error" in res:
                print(f"  ! InfluxDB fout ({measurement}): {res['error']}", file=sys.stderr)
                continue
            for serie in res.get("series", []):
                kolommen = serie["columns"]
                for rij in serie["values"]:
                    dag = epoch_naar_datum(rij[0])
                    row = per_dag.setdefault(dag, {"datum": dag})
                    for col, val in zip(kolommen, rij):
                        if col != "time" and val is not None:
                            row[col] = val
        except (requests.RequestException, ValueError, KeyError) as e:
            print(f"Fout bij '{measurement}': {e}", file=sys.stderr)

    if not per_dag:
        print("Geen weekdata gevonden!", file=sys.stderr)
        sys.exit(1)

    rows = [per_dag[d] for d in sorted(per_dag)][-7:]
    for row in rows:
        for k, v in row.items():
            if isinstance(v, float):
                row[k] = round(v, 1)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    output_path = OUTPUT_DIR / OUTPUT_FILE
    with open(output_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDNAMES, restval="")
        writer.writeheader()
        writer.writerows(rows)

    print(f"Export klaar: {output_path}")
    print(f"{len(rows)} dagen weggeschreven")


if __name__ == "__main__":
    main()
