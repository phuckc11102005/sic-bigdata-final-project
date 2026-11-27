# Data Flow

**Status:** Approved design; acquisition, Silver/Gold processing, and the Gold-backed dashboard have been implemented and verified. Dashboard smoke-check date: 2026-11-27.

```mermaid
flowchart TD
  S[TLC monthly page] --> D[Download 12 Yellow Taxi Parquet files + zone lookup]
  D --> M[Manifest: URLs, access time, bytes, checksums, schemas]
  D --> R[Raw: unchanged, outside Git]
  R --> V[PySpark schema and quality validation]
  V -->|passes rules| A[Silver accepted typed trips]
  V -->|fails rules| X[Silver rejected records + reason codes]
  A --> G[Gold demand by pickup time and pickup/drop-off zone]
  A --> Q[Gold accepted flags and optional-field NULL counts]
  X --> Q[Gold rejected totals, reason codes and NULL counts]
  G --> P[Gold Parquet]
  Q --> P
  P -->|read-only mount| U[DuckDB in dashboard service]
  U --> B[Streamlit dashboard · localhost:8501]
  V --> E[Run logs and experiment metrics]
```

| Stage | Input | Work | Output/evidence |
|---|---|---|---|
| Acquire | TLC 2024 Yellow Taxi Parquet and taxi-zone lookup CSV | Download from direct official links; no scraping; record source metadata and checksum. | Acquired immutable raw files (693,014,044 bytes including lookup), manifest, observed schema and bytes. |
| Bronze | Raw files | Validate readability and month schema; retain source fields and source month. | Source-aligned view and schema report. |
| Silver | Bronze view and zone lookup | Apply explicit types, derive duration/calendar fields, evaluate quality rules, enrich zones, preserve optional NULLs and non-blocking anomalies. | `data/silver/year=YYYY/month=MM/accepted` and `rejected` Parquet; per-month metrics and reconciliation. |
| Gold | Silver accepted/rejected only | Build demand by pickup date/hour/weekday; add pickup or drop-off zone for zone tables. Summarize accepted/rejected totals, reason/flag counts, and NULL counts/rates for five optional columns. | `data/gold/{demand_by_time,demand_by_pickup_zone,demand_by_dropoff_zone,quality_summary}/year=2024/month=MM/` Parquet; ETL and validation metrics under `results/metrics/`. |
| Serve | Four verified Gold Parquet datasets, mounted read-only into a separate Compose service | Validate schemas, query aggregates with DuckDB, and visualize with Streamlit. Do not mount/read raw, Silver, or trip-level records. | Local-only dashboard at `http://localhost:8501`; service limit 1 CPU / 2 GiB; schema, filters, empty/error states, and real Gold queries tested. Evidence and screenshots in `results/logs/phase5_*` and `results/screenshots/`. |
| Experiment | Existing Silver accepted Parquet only; January CSV is generated temporarily from Silver | Reuse the same three Gold demand aggregations for fixed January, January–March, January–June and January–December workloads. Compare those same aggregations on January Silver CSV (explicit Silver schema) vs Parquet. No acquisition, Silver ETL or Gold ETL is included. | Per-run read/cache, aggregation/write and validation timings; row counts, input/output bytes and part-file counts; Spark/container/runtime configuration, repetitions and cache uncertainty under `results/metrics/`. CSV and outputs are staged in a unique ignored temporary directory and removed after metrics are recorded. |

Quality checks produce reason codes and counts; a record may have multiple reasons. Anomaly-flagged accepted trips remain included in demand aggregates. Nullable measures are neither imputed nor silently converted to zero; Spark sums/averages skip NULLs and remain NULL when a group has no non-NULL input. Raw inputs are never changed. Only accepted Silver trips contribute to demand aggregates, and each Gold demand `trip_count` sum must reconcile with Silver accepted rows. Gold quality reason/flag/null counts and schemas are checked against Silver by a fresh Spark Parquet read.
