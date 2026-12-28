# EnergyLens — facilities energy intelligence

**Portfolio project 07 · Data analytics**  
A local, reproducible facility-energy analytics project that helps an analyst identify peaks, unusual load patterns, and prioritized investigations. All buildings, readings, events, tariffs, and conclusions are simulated; there is no connection to real meters.

## Problem and business question

Monthly totals conceal important operational patterns. Can a facilities analyst identify **when energy demand peaks, which building is most energy-intensive, and which hours differ from an expected occupancy- and temperature-adjusted baseline**?

EnergyLens combines an hourly synthetic dataset, a quality-checked SQLite pipeline, SQL analysis, an interpretable robust residual model, and an interactive browser-based dashboard. It is deliberately designed to be inspectable and runnable offline on an ordinary laptop.

## Run in two minutes

Requires only Python 3.10+ (tested on Python 3.12.16). No API key, pip dependency, database server, Docker, or paid software is needed.

- **Windows:** extract this project and double-click `run-windows.bat`. It uses Python and opens your browser once launched.
- **PowerShell:**

```powershell
py -3 -m energylens.server --open
```

- **Linux or macOS:**

```bash
python3 -m energylens.server --open
```

Open <http://127.0.0.1:8767>. The server generates the demo SQLite database inside the ignored `data/` directory on first run. Ctrl+C stops it. If port 8767 is unavailable, run `python -m energylens.server --port 8768 --open`.

The dashboard lets you:

1. Filter by building or date range.
2. Inspect total kWh, coincident site peak kW, cost under fictional time-of-use tariffs, and model-review flags.
3. Compare actual daily consumption against the baseline.
4. Explore mean meter-hour usage by weekdays and hours.
5. Inspect peak versus off-peak consumption and normalized building intensity.
6. Review high-residual readings, then export the daily time series as CSV.

## Data provenance and scope

`energylens/pipeline.py` generates original fictional observations using seeded Python random numbers (default seed **2027**). No downloaded dataset, proprietary source, personal information or external code repository is used.

3 fictional buildings × 120 days × 24 hours = **8,640 meter-hours**, January–April 2026. Each hour includes building identity, dry-bulb temperature, interval energy, synthetic event label, and fictional time-of-use tariff. Building sizes and occupational patterns are fictional. The generator mimics greater weekday occupancy and cooling loads above 22°C, ordinary noise, occasional normal transient variation, and planted surges, meter drops and subtle drifts. The generator is *not* a calibrated simulation or physical building model.

### Metric definitions

| Metric | Definition |
|---|---|
| Energy | Sum of hourly interval energy in kWh, reported in MWh |
| Coincident peak | Maximum sum of meter-hour kWh across selected buildings **at the same hour**; one-hour average kW equals interval kWh numerically |
| Load factor | Total kWh / (number of hours × maximum coincident hourly average kW) |
| Period energy intensity | Selected period kWh / fictional floor area m²; not annualized |
| Night share | Energy from 22:00–05:59 / total selected energy |
| Peak tariff window | 17:00–21:59; fictional ₹9.5/kWh versus off-peak ₹4.8 and standard ₹6.8 |
| Illustrative cost | Sum of meter kWh × applicable fictional interval tariff; does not include utility-specific charges/taxes |
| Flag | Held-out residual exceeding ±4.6 robust scales; an investigation lead, not a confirmed fault |

The pipeline validates exactly one row per expected building-hour, timestamps, unique composite keys, finite non-negative consumption and plausible temperature bounds; SQLite enforces its own key and domain constraints.

## Architecture and methods

```text
Seeded event and reading generator
              |
 Data validation and schema constraints
              |
Chronological 42-day fit / 78-day holdout
              |
Slot baseline + temperature adjustment + residual score
              |
 SQLite readings, metadata, reusable SQL views
              |
Parameter-bound analysis API -> local dashboard + CSV
```

**Baseline:** group training readings by building, weekday/weekend, and hour. Define the cooling feature as `max(0, temperature - 22)` times an occupancy-related scaling factor. Estimate a per-building cooling coefficient with within-slot-centered ordinary least squares, to reduce confounding with occupancy. The expected reading equals a slot-specific median after removing estimated cooling plus that cooling term. Estimate each building's residual scale as 1.4826 × training median absolute deviation, with a 1.75 kWh floor. The anomaly score is the signed difference between observed and expected divided by that scale.

**Evaluation:** fit on the first 42 days (January 1–February 11); score subsequent 78 days (5,616 meter-hours). The event labels are used only to evaluate flags. Routine normal transient variations can be flagged and subtle planted faults can be missed. Test-period values do not feed the model fit.

```bash
python -m energylens.pipeline
python -m unittest discover -s tests -v
node --check web/app.js # optional developer JS syntax check
```

Run the pipeline with another seed and unique database path to explore sensitivity, e.g. `python -m energylens.pipeline --seed 2028 --db data/seed2028.sqlite3`, then start the server with that database. Rebuilding an existing database not identified as an EnergyLens database is refused.

## Verified findings — illustrative data ONLY

Default seed, full 120-day period:

| Observation | Result |
|---|---:|
| Total energy | 394.79 MWh |
| Coincident site peak | 330.348 kW on Apr 16, 17:00 |
| Load factor | 41.50% |
| Peak tariff window energy | 20.45% |
| Night share | 14.65% |
| Beacon Lab intensity | 60.235 kWh/m² |
| Atlas Office intensity | 36.108 kWh/m² |
| Cove Service Hub intensity | 29.296 kWh/m² |
| Review flags | 46 |
| Illustrative tariff total | ₹28,16,706.45 |

The fictional lab has the highest energy intensity and night share. This is a cue to examine its operating schedule and required continuous loads **before** proposing changes. The peak window accounts for about one fifth of simulated consumption; an analyst could investigate load-shifting feasibility with facilities staff, not assume a cost saving. The largest negative flag is a planted meter drop at Beacon; in real use it would need corroboration against maintenance logs and meter telemetry.

### Synthetic holdout performance

| True positive | False positive | False negative | True negative |
|---:|---:|---:|---:|
| 44 | 2 | 9 | 5,561 |

Precision 95.65%, recall 83.02%, F1 88.89%. These are **not field accuracy estimates**. This benchmark uses the same authored simulator family for fitting and validation, and labels are injected. The baseline misses several subtle planted drifts; thresholds are not calibrated to a real operational false-alarm budget. Real-world rollout would require real data validation, independent labels, weather and equipment context, seasonal drift checks, and meter calibration. Cost is illustrative, not a billing or savings claim.

See `docs/build-report.json`, `docs/dashboard-summary.json`, `docs/test-results.txt`, and `docs/entrypoint-test.txt` for reproduced artifacts.

## Implementation, testing, and limitations

- Python standard library only: SQLite, statistics, datetime, HTTP server, CSV and seeded generation.
- SQL schema and analytical queries: `sql/schema.sql`, `sql/analysis.sql`.
- Browser dashboard: vanilla HTML/CSS/JavaScript and SVG, no frontend framework or external request.
- Query APIs: `/api/info`, `/api/dashboard?building=ALL&start=2026-01-01&end=2026-04-30`, `/api/export`.
- 33 automated tests passed in Python 3.12: deterministic generation, key coverage, invalid readings, no holdout leakage, tariff formulas, peak and aggregate SQL reconciliation, filter validation, unrelated DB protection, JSON API routes, CSV export and Host-header guard. Actual command-line server launch and HTTP smoke were verified; JavaScript syntax checked.
- Browser rendering could not be verified in the build environment because a working headless Chromium binary was unavailable. No screenshots are supplied. Please open the local dashboard on Windows before posting. This single-user localhost prototype has no authentication or production deployment security; do not bind it to a public network.
- Not tested: live meters, calendar holidays, multiple time zones/DST, subhourly demand, inter-meter synchronization, carbon accounting, enterprise permissions, out-of-distribution climate, or tariff rules of a real utility.
- Built with AI-assisted development; review and run the demo yourself before presenting it in interviews.


## Verified demo evidence

The graphic below is generated from the measured synthetic demo results. It is not a screenshot or production deployment evidence.

![Measured synthetic demo results](docs/verification-evidence.png)
