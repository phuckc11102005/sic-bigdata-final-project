# Test Report — Phase 1 and Phase 2

**Run date:** 2026-11-23
**Environment:** Windows 11; Docker Compose; `apache/spark:4.3.0-java21-python3`; Java 21.0.13; Python 3.10.12; Spark/PySpark 4.3.0; local Spark `local[4]`; container limit 4 CPU / 8 GB RAM.

## Phase 1 — source acquisition and profile

| Test group | Result | Evidence |
|---|---|---|
| TLC acquisition | PASS — 13 files; HTTP 200 recorded; SHA-256 and size recorded | `data/metadata/acquisition_manifest.json` |
| Spark source profile | PASS — 12 trip files read; 41,169,720 rows; 19 consistent fields; 265-row zone lookup | `data/metadata/observed_source_profile.json` |
| Regression tests | PASS — 5/5 | `results/logs/phase1_tests.log` |

## Phase 2 — January pilot

The January Parquet was profiled before defining cleaning rules, then processed before running the full-year job.

| Measure | Observed |
|---|---:|
| Source rows | 2,964,624 |
| Exact duplicate source rows | 0 |
| Accepted | 2,963,736 |
| Quarantined | 888 |
| Reject reasons | 870 nonpositive durations; 18 pickups outside January |
| Zone lookup | 265 unique IDs; 0 accepted rows without either zone name |
| ETL time | 100.305 seconds for the initial pilot pipeline run |
| Row reconciliation | PASS — source = accepted + quarantined |

The five optional fields `passenger_count`, `RatecodeID`, `store_and_fwd_flag`, `congestion_surcharge`, and `Airport_fee` each had 140,162 NULLs before cleaning and 140,051 among accepted rows. Their NULL rates were 4.7278% before and 4.7255% after; missing values were preserved.

## Full-year Silver ETL

All twelve months were processed after the January pilot passed. `results/logs/phase2_full_etl.log` records the execution; `results/metrics/phase2_silver_etl.json` contains the reconciled run summary and monthly detail.

| Month | Source rows | Accepted | Quarantined | Exact duplicate copies |
|---|---:|---:|---:|---:|
| 2024-01 | 2,964,624 | 2,963,736 | 888 | 0 |
| 2024-02 | 3,007,526 | 3,006,707 | 819 | 1 |
| 2024-03 | 3,582,628 | 3,581,477 | 1,151 | 0 |
| 2024-04 | 3,514,289 | 3,513,191 | 1,098 | 0 |
| 2024-05 | 3,723,833 | 3,722,653 | 1,180 | 0 |
| 2024-06 | 3,539,193 | 3,538,002 | 1,191 | 0 |
| 2024-07 | 3,076,903 | 3,075,787 | 1,116 | 1 |
| 2024-08 | 2,979,183 | 2,978,114 | 1,069 | 0 |
| 2024-09 | 3,633,030 | 3,631,820 | 1,210 | 0 |
| 2024-10 | 3,833,771 | 3,832,727 | 1,044 | 2 |
| 2024-11 | 3,646,369 | 3,644,458 | 1,911 | 0 |
| 2024-12 | 3,668,371 | 3,667,114 | 1,257 | 0 |
| **Total** | **41,169,720** | **41,155,786** | **13,934** | **4** |

The total elapsed time is one full-year local run (15 minutes 57.174 seconds), not a cluster benchmark. Total source trip Parquet size was 693,001,713 bytes. Accepted Parquet is 1,091,910,157 bytes; quarantine Parquet is 1,076,271 bytes.

### Quality and output validation

- Rejection reason counts: `NONPOSITIVE_TRIP_DURATION` 13,510; `PICKUP_OUTSIDE_SOURCE_MONTH` 420; `DUPLICATE_EXACT` 4. The per-row reason arrays and accepted/rejected counts reconcile for every month.
- For each of five optional fields, NULL count was 4,091,232 before cleaning (9.9375%) and 4,089,638 among accepted rows (9.9370%). No imputation was applied.
- Accepted anomaly flags (counts may overlap): zero distance 765,175; distance over 100 miles 1,612; duration over 24 hours 233; negative fare 730,965; negative total 609,298. These rows remain accepted and flagged.
- Accepted schema has 30 fields; rejected schema has 31 fields, including `quality_reasons`. Timestamp fields remain `timestamp_ntz`; derived date/hour/weekday and duration types were verified.
- A second Spark read of all 24 output datasets counted 41,155,786 accepted and 13,934 quarantined rows. It found 0 accepted rows with missing zone names, nonpositive duration, or pickup month inconsistent with source; 0 rejected rows lacked a reason. PASS — `results/metrics/phase2_silver_validation.json`.
- Unit/regression suite: **7/7 PASS in 13.942 seconds** — `results/logs/phase2_tests.log`.
- Staging/rerun: two repeated January runs on an isolated output root wrote the same 2,963,736 accepted and 888 rejected rows; no staging/backup directories remained. The final atomic-overwrite run on the real January partition also reconciled. Evidence: `results/metrics/phase2_january_rerun_validation.json`, `results/logs/phase2_atomic_rerun.log`, `results/logs/phase2_january_atomic_rerun.log`.

## Failures and fixes

- The first full-row equality comparison for rerun verification exhausted the Spark Java heap during the comparison shuffle; both ETL reruns had already completed with stable counts. Staging/overwrite behavior was then tested using repeated January runs and output row counts. Exact whole-dataset equality remains unverified.
- An initial post-run output check compared the twelve-month outputs to a one-month summary overwritten by a pilot command. The metrics writer was corrected so month/alternate-output runs use separate summary files; the full-year rollup was rebuilt from the twelve monthly metrics and full-run log. A subsequent Spark reread passed all full-year checks.
- The first Docker command during setup had failed because Docker Desktop was stopped; starting the existing service resolved it. No software or system configuration was installed/changed during these tests.

## Not covered / remaining

Gold aggregation, CSV-versus-Parquet comparison, 1/3/6-month scaling experiments, dashboard smoke test, multi-node behavior, and final report/presentation are **NOT RUN**. The ETL has only been demonstrated on local single-machine Spark.
