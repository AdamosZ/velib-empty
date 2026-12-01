# velib-empty

**When and where do Vélib' stations run out of bikes, or out of space to return one?**

Vélib' Métropole publishes a live feed of every station (about 1,500 of them), but
it only shows *right now*. It has no history. This repo builds the history
itself. A GitHub Actions job takes a snapshot of every station every 15 minutes
and commits it to [`data/snapshots/`](data/snapshots/). No server, no database,
no cost.

> **Status: collecting.** Findings will be added here once there are at least
> two full weeks of snapshots.

<!-- ![When Vélib' stations are empty](results/heatmap.png) -->

## What it measures

- **Empty:** an open station with 0 bikes, so you can't take one.
- **Full:** an open station with 0 free docks, so you can't return one.
- Both are given as the share of open stations, by day of the week and hour
  (Paris time), plus a per-station ranking and a map.

## Method

- **Source:** the official GBFS feed,
  `velib-metropole-opendata.smovengo.cloud/.../station_status.json`, plus
  `station_information.json` for names, coordinates and capacity.
- **Sampling:** every 15 minutes via `cron`. GitHub can delay scheduled runs, so
  every row carries the real fetch time (`ts`). The analysis never assumes a
  regular grid.
- **Cleaning:** stations that are closed (not installed, not renting or not
  accepting returns) are excluded. So are stations whose last report is more
  than an hour old (`age_s`). The feed contains stations that haven't reported
  in years. Snapshots with fewer than 1,000 usable stations are treated as a
  broken feed and dropped.
- **Uncertainty:** 95% bootstrap CIs that resample **whole days**, because two
  snapshots 15 minutes apart are not independent observations.

## Limitations

- The feed reports bikes, not *working* bikes. A station showing 1 bike with a
  flat tyre counts as "not empty", so real emptiness is higher than measured.
- The feed doesn't split mechanical and electric bikes (those fields are empty
  in the public feed), so "empty" means no bike of any kind.
- A few weeks in December is one season, with holidays and weather. It isn't a
  yearly average.
- Vélib' rebalances stations with trucks. This measures the result of that, not
  demand itself.

## Run it

```bash
pip install -e ".[dev]"
make snapshot   # take one snapshot now
make analyze    # writes results/ from everything in data/snapshots/
pytest -q
```

Collection runs by itself from [`.github/workflows/snapshot.yml`](.github/workflows/snapshot.yml).
The snapshot script uses only the Python standard library.

## Data

Raw snapshots: one CSV per UTC day, one row per station per snapshot:
`ts, station_id, bikes, docks, installed, renting, returning, age_s`.
Source data © Vélib' Métropole, published as open data.
