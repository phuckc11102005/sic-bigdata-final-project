# System Architecture

**Status:** Approved design, finalized 2026-11-23. Acquisition and source profiling are implemented; ETL, serving and experiments remain pending.

## Components

| Component | Role |
|---|---|
| TLC monthly Parquet and taxi-zone CSV | Official trip data and zone labels. |
| Python acquisition/manifest script | Fetches twelve approved monthly files and lookup; records URL, date, bytes and SHA-256. Spark profiler records row counts and observed schema. |
| Docker Compose Spark service | Spark 4.3.0 / Python 3.10 / Java 21, local mode, 4 CPU and 8 GB RAM limit. |
| Bronze | Source-aligned raw files kept unchanged outside Git. |
| Silver | Typed records and derived fields; rejected records retained with reason codes. |
| Gold | Aggregates by month, pickup hour/weekday and pickup/drop-off zones; quality summaries. |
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
  silver/valid/year=2024/month=MM/...
  silver/rejected/year=2024/month=MM/...
  gold/trips_by_hour/year=2024/month=MM/...
  gold/trips_by_zone/year=2024/month=MM/...
  gold/quality/year=2024/month=MM/...
results/metrics/  results/logs/  results/screenshots/
```

Raw and generated data are excluded from Git. The source tree and configuration are mounted at `/workspace` in Docker.

## Processing contract

1. Acquire exact files from TLC; save source URL/date, size, checksum, row count and schema.
2. Inspect each monthly Parquet schema and compare required fields to the TLC dictionary.
3. Fail clearly if required columns are missing or incompatible.
4. Add source-month metadata; parse/cast into Silver without altering raw inputs.
5. Apply named quality checks; retain rejects and reason codes.
6. Join pickup/drop-off zone IDs to the official lookup and count unmatched IDs.
7. Write accepted/rejected data and Gold aggregates as Parquet, partitioning by year/month where useful.
8. Persist row reconciliation, quality counts, settings, runtime and output sizes.
9. Dashboard queries Gold only and labels period and aggregation level.

## Runtime and recovery

- Run one local Spark job at a time in a container capped at 4 CPU and 8 GB memory.
- Process monthly inputs in batches; use deterministic, rerunnable outputs and write to a temporary target before publishing a completed output.
- Keep raw files so processing can be repeated. Log monthly progress so a failed run can resume without rewriting completed months.
- Do not collect trip-level data to the Spark driver; aggregate in Spark before serving.
- No HDFS, cluster manager, Kafka, Hive or ML runtime is included.

## Limits

TLC says trip records are supplied by technology providers and does not guarantee their accuracy. Findings describe submitted Yellow Taxi records, not all city travel. Local Spark is an educational single-machine run, not horizontal cluster scaling.
