"""Kleine helper voor InfluxDB 1.x via de HTTP-API (/query, InfluxQL)."""

import requests
from config import INFLUX_DB, INFLUX_PASS, INFLUX_URL, INFLUX_USER


def run_query(query: str) -> dict:
    params = {"db": INFLUX_DB, "q": query, "epoch": "s"}
    resp = requests.get(
        f"{INFLUX_URL}/query",
        params=params,
        auth=(INFLUX_USER, INFLUX_PASS),
        timeout=15,
    )
    resp.raise_for_status()
    return resp.json()
