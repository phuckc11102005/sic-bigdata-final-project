# Changelog

## 2026-11-23 — Phase 1: data acquisition and source profile

- Added resumable TLC source downloader with per-file acquisition metadata and SHA-256.
- Added Spark source profiler and persisted physical schemas and row counts.
- Acquired 12 Yellow Taxi monthly files and taxi-zone lookup; recorded 41,169,720 trip rows.
- Added source-profile regression tests and documentation of actual runtime/results.
- Added Git ignore rules for raw/reference data, local configuration/secrets and generated ETL data.
- Local Git commit: `707e6c5 feat: add TLC data acquisition and source profiling`; no remote/push.
