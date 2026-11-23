# Test Report

**Run date:** 2026-11-23
**Scope:** Phase 1 source acquisition and profiling.
**Environment:** Windows 11 Home; Docker Compose; `apache/spark:4.3.0-java21-python3`; Java 21.0.13; Python 3.10.12; Spark/PySpark 4.3.0; Spark `local[4]`.

## Results

| Test group | Result | Evidence |
|---|---|---|
| TLC acquisition | PASS — 13 files downloaded; direct responses HTTP 200; recorded file hashes | `data/metadata/acquisition_manifest.json` |
| Spark file read/profile | PASS — all 12 monthly Parquet files and lookup opened; 41,169,720 taxi rows and 265 lookup rows counted | `data/metadata/observed_source_profile.json` |
| Regression tests | PASS — 5 tests in 4.237 seconds, including recomputing SHA-256 across all 13 files | `results/logs/phase1_tests.log` |

Observed trip Parquet size is 693,001,713 bytes; all acquired files including lookup total 693,014,044 bytes. The monthly trip schema is consistent: 19 columns, nullable fields, timestamp types `timestamp_ntz`, numeric values `int`/`bigint`/`double`, and one string field. Full schemas, sizes and counts are in the profile JSON.

## Failures and fixes

No test failures occurred in this phase. The first Docker daemon check failed because Docker Desktop was stopped. Starting the already-installed Docker Desktop restored the engine; the container started and runtime checks succeeded. No software installation or system configuration change was needed in this phase.

## Not covered

No ETL cleaning rule, rejected-record count, Silver/Gold output, quality finding, benchmark, dashboard, screenshot, final report, or multi-node behavior has been tested. These remain **NOT RUN**.
