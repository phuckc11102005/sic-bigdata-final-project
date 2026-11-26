# System Architecture

**Status:** Approved design, finalized 2026-11-23. Acquisition, source profiling, Silver ETL and Gold analytics are implemented and validated on the selected 2024 data. Serving and broader experiments remain pending.

## Components

| Component | Role |
|---|---|
| TLC monthly Parquet and taxi-zone CSV | Official trip data and zone labels. |
| Python acquisition/manifest script | Fetches twelve approved monthly files and lookup; records URL, date, bytes and SHA-256. Spark profiler records row counts and observed schema. |
| Docker Compose Spark service | Spark 4.3.0 / Python 3.10 / Java 21, local mode, 4 CPU and 8 GB RAM limit. |
| Bronze | Source-aligned raw files kept unchanged outside Git. |
| Silver | Typed, zone-enriched records and derived fields; rejected records retained with reason codes. |
| Gold | Three accepted-trip demand aggregates (pickup time, pickup zone, drop-off zone) and a Silver quality summary with totals, reject reasons, anomaly flags and optional-field NULL counts/rates. |
| Parquet | Source and analytical storage. CSV is produced only for one controlled format comparison. |
| DuckDB + Streamlit | Local SQL over Gold Parquet and dashboard serving, after pipeline output exists. |
| Run metadata | Schemas, row counts, rejects, timings, settings and output sizes. |

## Data layout

```text
data/
  raw/tlc_yellow_2024/yellow_tripdata_2024-01.parquet ... 2024-12.parquet
  raw/tlc_yellow_2024/taxi_zone_lookup.csv
  metadata/acquisition_manifest.json
  metadata/observed_source_profile.json
  silver/year=2024/month=MM/accepted/...
  silver/year=2024/month=MM/rejected/...
  gold/demand_by_time/year=2024/month=MM/...
  gold/demand_by_pickup_zone/year=2024/month=MM/...
  gold/demand_by_dropoff_zone/year=2024/month=MM/...
  gold/quality_summary/year=2024/month=MM/...
results/metrics/  results/logs/  results/screenshots/
```

Raw and generated data are excluded from Git. The source tree and configuration are mounted at `/workspace` in Docker.

## Processing contract

1. Acquire exact files from TLC; save source URL/date, size, checksum, row count and schema.
2. Inspect each monthly Parquet schema and compare required fields to the TLC dictionary.
3. Fail clearly if required columns are missing or incompatible.
4. Add source-month metadata; parse/cast into Silver without altering raw inputs.
5. Apply named quality checks; retain rejects and reason codes, and preserve optional NULLs.
6. Join pickup/drop-off zone IDs to the official lookup; reject unknown IDs and count unmatched accepted rows.
7. Write accepted/rejected Silver Parquet to a staging directory, then publish the complete month by directory rename; reruns replace that month.
8. Persist row reconciliation, per-column NULL rates, quality counts, output schemas, runtime and output sizes.
9. Build four Gold Parquet datasets from Silver accepted/rejected only; validate output schemas, aggregate trip totals, rejection reasons, anomaly flags and NULL counts against a fresh Silver/Gold Spark read before serving.

Gold dataset names, exact row grain, field types, metric formulas, NULL/anomaly treatment and partition keys are specified in `docs/DATA_DICTIONARY.md`. All outputs are stored at `data/gold/<dataset>/year=2024/month=MM/`. A month is staged before publication; on a failed multi-output publish, already-published monthly paths are rolled back from backups. Gold reruns replace the targeted month and leave other months unchanged.

## Runtime and recovery

- Run one local Spark job at a time in a container capped at 4 CPU and 8 GB memory.
- Process monthly inputs in batches; use deterministic, rerunnable outputs and write to a temporary target before publishing a completed output.
- Keep raw files so processing can be repeated. Run one month with `--month N` to retry or continue from a specific month; `--all` intentionally rewrites all twelve monthly outputs.
- Do not collect trip-level data to the Spark driver; aggregate in Spark before serving.
- No HDFS, cluster manager, Kafka, Hive or ML runtime is included.

## Limits

TLC says trip records are supplied by technology providers and does not guarantee their accuracy. Findings describe submitted Yellow Taxi records, not all city travel. Local Spark is an educational single-machine run, not horizontal cluster scaling.
