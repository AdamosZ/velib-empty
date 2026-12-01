"""When and where do Vélib' stations run out of bikes (or docks)?

Reads data/snapshots/*.csv + data/stations.csv, writes results/*.csv and results/*.png.
Run with: PYTHONPATH=src python -m velib_empty.analyze
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
SNAP_DIR = ROOT / "data" / "snapshots"
STATIONS_CSV = ROOT / "data" / "stations.csv"
OUT = ROOT / "results"

TZ = "Europe/Paris"
STALE_S = 3600          # a station that hasn't reported for an hour is not trusted
MIN_SNAPSHOT_STATIONS = 1000  # drop snapshots where the feed was obviously broken
DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


def load(snap_dir: Path = SNAP_DIR) -> pd.DataFrame:
    files = sorted(snap_dir.glob("*.csv"))
    if not files:
        raise SystemExit(f"no snapshots in {snap_dir}")
    df = pd.concat((pd.read_csv(f) for f in files), ignore_index=True)
    return df


def clean(df: pd.DataFrame) -> pd.DataFrame:
    """Keep stations that are open for business and reporting recently."""
    df = df.drop_duplicates(["ts", "station_id"])
    ok = (df.installed == 1) & (df.renting == 1) & (df.returning == 1) & (df.age_s <= STALE_S)
    df = df[ok].copy()
    sizes = df.groupby("ts").station_id.transform("size")
    df = df[sizes >= MIN_SNAPSHOT_STATIONS].copy()
    local = pd.to_datetime(df.ts, unit="s", utc=True).dt.tz_convert(TZ)
    df["date"] = local.dt.date
    df["weekday"] = local.dt.dayofweek
    df["hour"] = local.dt.hour
    df["empty"] = df.bikes == 0
    df["full"] = df.docks == 0
    return df


def per_snapshot(df: pd.DataFrame) -> pd.DataFrame:
    g = df.groupby("ts")
    out = g.agg(stations=("station_id", "size"), empty=("empty", "mean"), full=("full", "mean"),
                date=("date", "first"), weekday=("weekday", "first"), hour=("hour", "first"))
    return out.reset_index()


def heatmap(snap: pd.DataFrame, col: str) -> pd.DataFrame:
    """Mean share of stations in state `col` by weekday x hour (Paris time)."""
    h = snap.pivot_table(index="weekday", columns="hour", values=col, aggfunc="mean")
    return h.reindex(index=range(7), columns=range(24))


def bootstrap_mean_by_day(snap: pd.DataFrame, col: str, mask: pd.Series, n: int = 2000,
                          seed: int = 0) -> tuple[float, float, float]:
    """Mean of `col` over snapshots in `mask`, with a 95% CI resampling whole days
    (snapshots from the same day are not independent)."""
    sub = snap[mask]
    daily = sub.groupby("date")[col].agg(["sum", "count"])
    if len(daily) == 0:
        return (np.nan, np.nan, np.nan)
    point = daily["sum"].sum() / daily["count"].sum()
    rng = np.random.default_rng(seed)
    idx = rng.integers(0, len(daily), size=(n, len(daily)))
    s, c = daily["sum"].to_numpy()[idx].sum(1), daily["count"].to_numpy()[idx].sum(1)
    lo, hi = np.percentile(s / c, [2.5, 97.5])
    return float(point), float(lo), float(hi)


def per_station(df: pd.DataFrame, stations: pd.DataFrame | None) -> pd.DataFrame:
    st = df.groupby("station_id").agg(snapshots=("ts", "size"), empty_share=("empty", "mean"),
                                      full_share=("full", "mean")).reset_index()
    if stations is not None:
        st = st.merge(stations, on="station_id", how="left")
    return st.sort_values("empty_share", ascending=False)


def main() -> None:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    OUT.mkdir(exist_ok=True)
    raw = load()
    df = clean(raw)
    snap = per_snapshot(df)
    stations = pd.read_csv(STATIONS_CSV) if STATIONS_CSV.exists() else None
    st = per_station(df, stations)

    weekday = snap.weekday < 5
    summary = []
    for col in ("empty", "full"):
        for label, mask in [("all", snap.weekday >= 0), ("weekday", weekday), ("weekend", ~weekday),
                            ("weekday 08-09h", weekday & snap.hour.eq(8)),
                            ("weekday 18-19h", weekday & snap.hour.eq(18)),
                            ("night 02-05h", snap.hour.between(2, 4))]:
            m, lo, hi = bootstrap_mean_by_day(snap, col, mask)
            summary.append({"state": col, "window": label, "share": m, "ci_lo": lo, "ci_hi": hi,
                            "snapshots": int(mask.sum())})
    summary = pd.DataFrame(summary)

    span = pd.to_datetime(snap.ts, unit="s", utc=True).dt.tz_convert(TZ)
    meta = pd.DataFrame([{
        "first_snapshot": span.min().isoformat(), "last_snapshot": span.max().isoformat(),
        "days": snap.date.nunique(), "snapshots": len(snap),
        "stations_median": int(snap.stations.median()), "station_rows": len(df),
        "rows_dropped_closed_or_stale": len(raw) - len(df),
        "stations_never_empty": int((st.empty_share == 0).sum()),
        "stations_empty_over_25pct": int((st.empty_share > 0.25).sum()),
        "stations_total": len(st),
    }])

    summary.to_csv(OUT / "summary.csv", index=False)
    meta.to_csv(OUT / "meta.csv", index=False)
    st.to_csv(OUT / "stations.csv", index=False)
    heatmap(snap, "empty").round(4).to_csv(OUT / "heatmap_empty.csv")
    heatmap(snap, "full").round(4).to_csv(OUT / "heatmap_full.csv")

    # Chart 1: weekday x hour heatmaps
    fig, axes = plt.subplots(2, 1, figsize=(11, 6.5), constrained_layout=True)
    for ax, col, title, cmap in [(axes[0], "empty", "No bike to take", "Oranges"),
                                 (axes[1], "full", "No dock to return a bike", "Blues")]:
        h = heatmap(snap, col) * 100
        im = ax.imshow(h.to_numpy(), aspect="auto", cmap=cmap, vmin=0)
        ax.set_yticks(range(7), DAYS)
        ax.set_xticks(range(0, 24, 2), [f"{x}h" for x in range(0, 24, 2)])
        ax.set_title(f"{title}: % of Vélib' stations, by day and hour (Paris time)", loc="left")
        fig.colorbar(im, ax=ax, label="% of stations")
    fig.savefig(OUT / "heatmap.png", dpi=150)

    # Chart 2: map of how often each station is empty
    if stations is not None:
        fig, ax = plt.subplots(figsize=(8, 7), constrained_layout=True)
        s = st.dropna(subset=["lat", "lon"]).sort_values("empty_share")
        sc = ax.scatter(s.lon, s.lat, c=s.empty_share * 100, s=10, cmap="magma_r", vmin=0,
                        vmax=max(5, np.nanpercentile(s.empty_share * 100, 98)))
        ax.set_aspect(1 / np.cos(np.radians(48.86)))
        ax.set_xticks([]), ax.set_yticks([])
        ax.set_title("How often each Vélib' station has no bike (% of snapshots)", loc="left")
        fig.colorbar(sc, ax=ax, label="% of time empty")
        fig.savefig(OUT / "map.png", dpi=150)

    print(meta.T.to_string(header=False))
    print(summary.to_string(index=False))


if __name__ == "__main__":
    main()
