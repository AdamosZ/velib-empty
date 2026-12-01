"""Take one snapshot of every Vélib' Métropole station and append it to today's CSV.

Standard library only, so the GitHub Actions job needs no install step.
Run with: PYTHONPATH=src python -m velib_empty.snapshot
"""
from __future__ import annotations

import csv
import json
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

BASE = "https://velib-metropole-opendata.smovengo.cloud/opendata/Velib_Metropole"
STATUS_URL = f"{BASE}/station_status.json"
INFO_URL = f"{BASE}/station_information.json"

ROOT = Path(__file__).resolve().parents[2]
SNAP_DIR = ROOT / "data" / "snapshots"
STATIONS_CSV = ROOT / "data" / "stations.csv"

STATUS_FIELDS = ["ts", "station_id", "bikes", "docks", "installed", "renting", "returning", "age_s"]
INFO_FIELDS = ["station_id", "name", "lat", "lon", "capacity"]


def fetch(url: str, retries: int = 3) -> dict:
    last = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "velib-empty (github.com/AdamosZ/velib-empty)"})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except Exception as e:  # network hiccup: wait and retry
            last = e
            time.sleep(5 * (attempt + 1))
    raise RuntimeError(f"could not fetch {url}: {last}")


def status_rows(payload: dict, now: int) -> list[dict]:
    rows = []
    for s in payload["data"]["stations"]:
        rows.append({
            "ts": now,
            "station_id": s["station_id"],
            "bikes": s.get("num_bikes_available", s.get("numBikesAvailable")),
            "docks": s.get("num_docks_available", s.get("numDocksAvailable")),
            "installed": int(s.get("is_installed", 0)),
            "renting": int(s.get("is_renting", 0)),
            "returning": int(s.get("is_returning", 0)),
            "age_s": max(0, now - int(s.get("last_reported") or 0)),
        })
    return rows


def append_csv(path: Path, fields: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    new = not path.exists()
    with path.open("a", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields)
        if new:
            w.writeheader()
        w.writerows(rows)


def write_stations(payload: dict) -> None:
    rows = sorted(
        ({"station_id": s["station_id"], "name": s.get("name", ""), "lat": s.get("lat"),
          "lon": s.get("lon"), "capacity": s.get("capacity")} for s in payload["data"]["stations"]),
        key=lambda r: r["station_id"],
    )
    STATIONS_CSV.parent.mkdir(parents=True, exist_ok=True)
    with STATIONS_CSV.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=INFO_FIELDS)
        w.writeheader()
        w.writerows(rows)


def main() -> None:
    now = int(time.time())
    day = datetime.fromtimestamp(now, tz=timezone.utc).strftime("%Y-%m-%d")
    rows = status_rows(fetch(STATUS_URL), now)
    append_csv(SNAP_DIR / f"{day}.csv", STATUS_FIELDS, rows)
    # Station list changes rarely; refresh it once an hour (first run of each hour).
    if not STATIONS_CSV.exists() or datetime.fromtimestamp(now, tz=timezone.utc).minute < 15:
        write_stations(fetch(INFO_URL))
    print(f"{day}: {len(rows)} stations at {now}")


if __name__ == "__main__":
    main()
