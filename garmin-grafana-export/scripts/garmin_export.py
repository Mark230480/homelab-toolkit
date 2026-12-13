#!/usr/bin/env python3
"""Dagelijkse export van Garmin-data uit InfluxDB 1.x naar één CSV-regel.

Elke metric is een losse InfluxQL-query met `last()` over een venster van
2 dagen (7 dagen voor metrics die zelden updaten, zoals VO2max en gewicht).
Lukt een query niet, dan gaat de rest gewoon door; aan het eind zie je hoeveel
metrics gevonden en gemist zijn.

De measurements komen uit garmin-fetch-data (garmin-grafana).
"""
import csv
import sys
from datetime import datetime

import requests
from config import LOCAL_TZ, OUTPUT_DIR
from influx import run_query

OUTPUT_FILE_TEMPLATE = "garmin_export_{date}.csv"


def q(expr: str, alias: str, measurement: str, window: str = "2d") -> str:
    return f'SELECT {expr} AS {alias} FROM "{measurement}" WHERE time >= now() - {window}'


QUERIES = {
    "rusthartslag":       q('last("restingHeartRate")', "rusthartslag", "DailyStats"),
    "max_hartslag_dag":   q('last("maxHeartRate")', "max_hartslag_dag", "DailyStats"),
    "min_hartslag_dag":   q('last("minHeartRate")', "min_hartslag_dag", "DailyStats"),
    "laatste_hartslag":   q('last("HeartRate")', "laatste_hartslag", "HeartRateIntraday"),
    "stappen":            q('last("totalSteps")', "stappen", "DailyStats"),
    "afstand_m":          q('last("totalDistanceMeters")', "afstand_m", "DailyStats"),
    "verdiepingen":       q('last("floorsAscended")', "verdiepingen", "DailyStats"),
    "actieve_kcal":       q('last("activeKilocalories")', "actieve_kcal", "DailyStats"),
    "matige_min":         q('last("moderateIntensityMinutes")', "matige_min", "DailyStats"),
    "intensieve_min":     q('last("vigorousIntensityMinutes")', "intensieve_min", "DailyStats"),
    "laatste_stress":     q('last("stressLevel")', "laatste_stress", "StressIntraday"),
    "hoge_stress_min":    q('last("highStressDuration")/60', "hoge_stress_min", "DailyStats"),
    "body_battery":       q('last("BodyBatteryLevel")', "body_battery", "BodyBatteryIntraday"),
    "laatste_hrv":        q('last("hrvValue")', "laatste_hrv", "HRV_Intraday"),
    "laatste_ademhaling": q('last("BreathingRate")', "laatste_ademhaling", "BreathingRateIntraday"),
    "spo2_gem":           q('last("averageSpo2")', "spo2_gem", "DailyStats"),
    "slaap_score":        q('last("sleepScore")', "slaap_score", "SleepSummary"),
    "slaap_duur_min":     q('last("sleepTimeSeconds")/60', "slaap_duur_min", "SleepSummary"),
    "diepe_slaap_min":    q('last("deepSleepSeconds")/60', "diepe_slaap_min", "SleepSummary"),
    "rem_slaap_min":      q('last("remSleepSeconds")/60', "rem_slaap_min", "SleepSummary"),
    "lichte_slaap_min":   q('last("lightSleepSeconds")/60', "lichte_slaap_min", "SleepSummary"),
    "hrv_nacht":          q('last("avgOvernightHrv")', "hrv_nacht", "SleepSummary"),
    "vo2max_lopen":       q('last("VO2_max_value")', "vo2max_lopen", "VO2_Max", "7d"),
    "vo2max_fiets":       q('last("VO2_max_value_cycling")', "vo2max_fiets", "VO2_Max", "7d"),
    "fitness_age":        q('last("fitnessAge")', "fitness_age", "FitnessAge", "7d"),
    "gewicht_kg":         q('last("weight")/1000', "gewicht_kg", "BodyComposition", "7d"),
}


def parse_result(result_json: dict) -> dict:
    row = {}
    try:
        res = result_json["results"][0]
        if "error" in res:
            print(f"  ! InfluxDB fout: {res['error']}", file=sys.stderr)
            return row
        series = res.get("series")
        if not series:
            return row
        columns = series[0]["columns"]
        values = series[0]["values"][-1]
        for col, val in zip(columns, values):
            if col != "time" and val is not None:
                row[col] = val
    except (KeyError, IndexError):
        pass
    return row


def main() -> None:
    today = datetime.now(LOCAL_TZ).strftime("%Y-%m-%d")
    combined_row = {"datum": today}
    gevonden, gemist = 0, 0

    for label, query in QUERIES.items():
        try:
            parsed = parse_result(run_query(query))
            if parsed:
                combined_row.update(parsed)
                gevonden += 1
            else:
                print(f"  - geen data voor '{label}'", file=sys.stderr)
                gemist += 1
        except (requests.RequestException, ValueError, KeyError) as e:
            print(f"Fout bij query '{label}': {e}", file=sys.stderr)
            gemist += 1

    if len(combined_row) <= 1:
        print("Geen data gevonden!", file=sys.stderr)
        sys.exit(1)

    for k, v in combined_row.items():
        if isinstance(v, float):
            combined_row[k] = round(v, 1)

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    output_path = OUTPUT_DIR / OUTPUT_FILE_TEMPLATE.format(date=today)
    with open(output_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(combined_row.keys()))
        writer.writeheader()
        writer.writerow(combined_row)

    print(f"Export klaar: {output_path}")
    print(f"{gevonden} metrics gevonden, {gemist} gemist")


if __name__ == "__main__":
    main()
