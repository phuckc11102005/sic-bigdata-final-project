# Changelog

## 2026-11-26 — Phase 4: controlled experiments complete

- Completed 1/3/6/12-month local Spark scaling workloads (three repetitions each) and three paired January CSV/projected-Parquet repetitions using only Silver accepted.
- Matched the CSV and Parquet input projections, disabled CSV schema inference, validated output row/summary equality, and saved actual rows/bytes/timings/runtime metadata and logs.
- Final suite passed 18/18. Recorded initial configuration/heap/CSV-array failures and archived the asymmetric-input comparison as SUPERSEDED; recovered using `DISK_ONLY` and a shared demand-column projection.
- Phase 4 is complete. Results are local single-machine observations, not distributed-scaling or general performance claims; Phase 5 and Phase 6 remain NOT RUN.

## 2026-11-26 — Phase 3: Gold demand and quality analytics

- Added rerunnable Spark Gold ETL reading only Silver accepted/rejected Parquet; writes demand by pickup time, pickup zone and drop-off zone plus a Silver quality summary.
- Defined each output grain, schema, formulas, NULL/anomaly treatment and year/month partition layout in `docs/DATA_DICTIONARY.md`.
- Added monthly staging/publish rollback, unit tests for null summaries and safe reruns, and Spark Parquet validation of schemas and row/reason/flag/NULL reconciliation.
- Updated README, architecture, data flow, test plan/report and progress with verified execution evidence.

## 2026-11-23 — Phase 2: Silver ETL and data-quality validation

- Added schema-checked PySpark Silver processing with typed snake_case fields, derived calendar/duration fields, taxi-zone enrichment, and per-month accepted/quarantine Parquet outputs.
- Defined reject reason codes and non-blocking anomaly flags; preserve optional NULLs and suspicious-but-reviewable monetary/outlier values.
- Added duplicate quarantine, source-month/time validation, row/NULL/reason/schema metrics, staging-based overwrite publishing, and rerun-safe output behavior.
- Profiled January before setting rules, passed the pilot, then processed and reread all 12 months. Results are in `results/metrics/phase2_silver_etl.json` and `phase2_silver_validation.json`.
- Added Silver unit tests; final test suite passed 7/7. No GitHub repository was created and no push was performed.

## 2026-11-23 — Phase 1: data acquisition and source profile

- Added resumable TLC source downloader with per-file acquisition metadata and SHA-256.
- Added Spark source profiler and persisted physical schemas and row counts.
- Acquired 12 Yellow Taxi monthly files and taxi-zone lookup; recorded 41,169,720 trip rows.
- Added source-profile regression tests and documentation of actual runtime/results.
- Added Git ignore rules for raw/reference data, local configuration/secrets and generated ETL data.
- Local Git commit: `707e6c5 feat: add TLC data acquisition and source profiling`; no remote/push.
