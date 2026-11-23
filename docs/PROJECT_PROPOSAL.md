# Project Proposal — Approved Scope

**Status:** Project direction and scope finalized on 2026-11-23 at the user's request.
**Title:** *Analyzing NYC Yellow Taxi Demand and Data Quality with Apache Spark*
**Vietnamese title:** *Phân tích nhu cầu và chất lượng dữ liệu taxi vàng New York bằng Apache Spark*

## Decision

Build a reproducible batch pipeline and dashboard for **all 12 monthly Yellow Taxi trip files from calendar year 2024**, joined to the official TLC taxi-zone lookup. Run Apache Spark in local mode inside the project's Docker container. Focus on time/zone demand patterns, documented data-quality issues, and how processing behavior changes as the workload grows from one month to twelve.

2024 is selected because TLC lists all twelve monthly Parquet files for that year and its data predates the `cbd_congestion_fee` field that TLC says was added from 2025 onward. That keeps the selected year internally consistent. TLC publishes monthly Parquet trip files and warns it cannot guarantee their accuracy.

## Research questions

1. How does Yellow Taxi trip demand vary by hour, weekday, month and pickup zone during 2024?
2. Which pickup/drop-off zone pairs and time windows have the highest trip volume?
3. What records fail the documented quality checks, and which reasons account for those failures?
4. How do local Spark processing time and output size change as the workload grows from one month to the full year?
5. For one fixed month's workload and aggregation, how do Parquet and CSV affect read/aggregation time and storage size?

These are descriptive and engineering questions. Results will not claim causal effects, represent all NYC travel, or demonstrate multi-node scaling.

## Objectives and scope

- Acquire official Yellow Taxi Parquet for January–December 2024 plus the TLC taxi-zone lookup. Preserve raw files unchanged; record URL, date, bytes, SHA-256, row counts and observed schemas.
- Validate source schemas, parse/cast fields in Spark, measure quality issues, and retain rejected records with reason codes.
- Produce accepted typed Silver Parquet and Gold monthly/hourly/weekday/zone aggregates with reconciliation counts.
- Compare Spark local runs at 1, 3, 6 and 12 months. Compare CSV and Parquet for one same-month workload only.
- Provide a Streamlit dashboard over generated Gold data via DuckDB, displaying aggregates only.
- Use a single-machine Spark local-mode runtime in Docker, capped at 4 CPU and 8 GB RAM.

Excluded: green taxis, for-hire vehicle data, streaming, individual-level profiling, causal claims, ML, HDFS, Kafka, Hive, and multi-node cluster claims. Java is the Spark JVM runtime; there is no separate Java application.

## Dataset and terms

- **Primary:** [NYC TLC Trip Record Data](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page), Yellow Taxi, Jan–Dec 2024, monthly Parquet.
- **Lookup:** TLC Taxi Zone Lookup Table, linked from the official trip-record page.
- **Access review date:** 2026-11-23; the current TLC page lists all 12 monthly 2024 files.
- **Field reference:** [TLC Yellow Taxi data dictionary](https://www.nyc.gov/assets/tlc/downloads/pdf/data_dictionary_trip_records_yellow.pdf) dated 2025-03-18. The 2024 files are expected to use the Yellow Taxi fields documented there except the 2025-onward `cbd_congestion_fee`; actual physical Parquet types and month-specific differences must be checked after download.
- **Terms:** The TLC data registry links to [NYC.gov Terms of Use](https://www.nyc.gov/main/terms-of-use). This review did not confirm a separate dataset license for the direct TLC files. Cite TLC, retain the raw files locally, and do not redistribute them in Git.
- **Not yet measured:** downloaded file sizes, row counts, checksums, exact Parquet types, quality counts and all performance results.

## Architecture

```mermaid
flowchart LR
  A[TLC 2024 monthly Parquet + zone lookup] --> B[Download manifest + SHA-256]
  B --> C[Raw files, unchanged, outside Git]
  C --> D[PySpark in Docker, local mode]
  D --> E[Silver valid typed trips]
  D --> F[Rejected rows + reason codes]
  E --> G[Gold month/hour/weekday/zone aggregates]
  F --> H[Quality metrics]
  G --> I[Gold Parquet]
  H --> I
  I --> J[DuckDB]
  J --> K[Streamlit dashboard]
  D --> L[Run metadata and experiment metrics]
```

## Quality policy

Keep raw files unchanged. Validate required fields and report monthly schema differences. Flag missing essential timestamps/zone IDs, timestamp parse failures, drop-off at/before pickup, negative distance/fare/total, IDs outside the observed TLC lookup, and duplicate candidates. Preserve rejected rows with reason codes; never silently delete records. Deduplicate only if the actual source schema supports a defensible key. Only records passing documented rules contribute to chosen demand totals, with explicit count reconciliation.

## Experiments and evidence

Use fixed inputs and identical transformations for all comparisons. Measure 1/3/6/12-month Spark local workloads and one monthly Parquet-vs-CSV workload. Record input bytes/rows, wall-clock time, output bytes/file counts, Spark settings, repeat count and cache condition. Results stay **NOT RUN** until measured. Do not extrapolate multi-node performance.

## Risks

| Risk | Mitigation |
|---|---|
| Month-to-month schema differences | Inspect each acquired file and validate required fields. |
| Provider-submitted records have errors | Preserve raw data and report quality counts and limitations. |
| 16 GB host memory | 8 GB container cap, monthly processing, avoid collecting trip rows to the driver. |
| Location/time/fare combinations can reveal patterns | Dashboard zone/time aggregates only. |
| Separate data license is unclear | Follow NYC.gov terms, cite TLC, and do not redistribute raw downloads. |

## Milestones

1. **Approved:** topic and 2024 Yellow Taxi scope.
2. **Finalized:** architecture, data flow, logical dictionary and runtime choices in companion docs.
3. Acquire files and lookup; record source metadata, physical schemas, row counts and checksums.
4. Implement ingestion, validation, Silver/rejects/Gold, and run logging.
5. Execute correctness and performance experiments; record measured evidence.
6. Build dashboard from real Gold outputs.
7. Prepare Vietnamese report and slides from verified results.
8. Create/push a GitHub repository only after separate user approval.
