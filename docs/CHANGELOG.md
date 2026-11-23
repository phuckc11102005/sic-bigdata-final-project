# Changelog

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
