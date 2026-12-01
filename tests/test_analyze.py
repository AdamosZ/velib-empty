import numpy as np
import pandas as pd

from velib_empty.analyze import bootstrap_mean_by_day, clean, per_snapshot
from velib_empty.snapshot import status_rows


def make(n_stations=1200, ts=(1796000000, 1796000900)):
    rows = []
    for t in ts:
        for i in range(n_stations):
            rows.append({"ts": t, "station_id": i, "bikes": 0 if i % 4 == 0 else 3,
                         "docks": 0 if i % 10 == 0 else 5, "installed": 1, "renting": 1,
                         "returning": 1, "age_s": 60})
    return pd.DataFrame(rows)


def test_shares():
    snap = per_snapshot(clean(make()))
    assert np.allclose(snap["empty"], 0.25)
    assert np.allclose(snap["full"], 0.1)


def test_closed_and_stale_dropped():
    df = make()
    df.loc[df.station_id == 0, "renting"] = 0
    df.loc[df.station_id == 1, "age_s"] = 10_000
    out = clean(df)
    assert not out.station_id.isin([0, 1]).any()


def test_broken_snapshot_dropped():
    df = pd.concat([make(), make(n_stations=10, ts=(1796001800,))])
    assert 1796001800 not in set(clean(df).ts)


def test_bootstrap_constant():
    snap = per_snapshot(clean(make()))
    m, lo, hi = bootstrap_mean_by_day(snap, "empty", snap.ts > 0)
    assert m == lo == hi == 0.25


def test_status_rows_parses_gbfs():
    payload = {"data": {"stations": [{"station_id": 7, "num_bikes_available": 2, "num_docks_available": 9,
                                      "is_installed": 1, "is_renting": 1, "is_returning": 0,
                                      "last_reported": 100}]}}
    r = status_rows(payload, now=160)[0]
    assert (r["bikes"], r["docks"], r["returning"], r["age_s"]) == (2, 9, 0, 60)
