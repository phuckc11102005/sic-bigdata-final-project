# Data Flow

**Status:** Approved design. TLC acquisition and source profiling completed; Silver/Gold and experiments remain pending.

```mermaid
flowchart TD
  S[TLC monthly page] --> D[Download 12 Yellow Taxi Parquet files + zone lookup]
  D --> M[Manifest: URLs, access time, bytes, checksums, schemas]
  D --> R[Raw: unchanged, outside Git]
  R --> V[PySpark schema and quality validation]
  V -->|passes rules| A[Silver accepted typed trips]
  V -->|fails rules| X[Silver rejected records + reason codes]
  A --> Z[Join taxi-zone labels]
  Z --> G[Gold time/zone aggregates]
  X --> Q[Gold quality counts]
  G --> P[Gold Parquet]
  Q --> P
  P --> U[DuckDB]
  U --> B[Streamlit dashboard]
  V --> E[Run logs and experiment metrics]
```

| Stage | Input | Work | Output/evidence |
|---|---|---|---|
| Acquire | TLC 2024 Yellow Taxi Parquet and taxi-zone lookup CSV | Download from direct official links; no scraping; record source metadata and checksum. | Acquired immutable raw files (693,014,044 bytes including lookup), manifest, observed schema and bytes. |
| Bronze | Raw files | Validate readability and month schema; retain source fields and source month. | Source-aligned view and schema report. |
| Silver | Bronze view | Apply explicit types, derive duration/calendar fields, evaluate quality rules. | Accepted typed Parquet; rejected Parquet with reason codes; row counts. |
| Enrichment | Accepted trips and lookup | Join pickup/drop-off zone IDs to names; count unmatched IDs. | Zone-enriched Silver and join coverage. |
| Gold | Accepted trips and rejects | Aggregate demand/measures by month, hour, weekday and zones; summarize quality. | Gold Parquet and reconciliation metrics. |
| Serve | Gold Parquet | Query with DuckDB and visualize with Streamlit. | Dashboard of generated aggregates only. |
| Experiment | Fixed monthly input and transformations | Scale 1/3/6/12 months; compare one-month CSV/Parquet. | Timings, output sizes, settings, repeat and cache state; results **NOT RUN** until executed. |

Quality checks produce reason codes and counts; a record may have multiple reasons. Raw inputs are never changed. Only records passing documented rules contribute to accepted-trip aggregates, and Gold counts must reconcile with Silver accepted rows.
