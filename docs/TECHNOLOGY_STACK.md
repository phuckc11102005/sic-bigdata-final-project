# Technology Stack

**Status:** Approved project stack, updated 2026-11-27. Acquisition, profiling, Silver/Gold analytics, Phase 4 experiments, and the Phase 5 dashboard have been implemented and verified on the selected 2024 data.

| Technology | Role | Decision |
|---|---|---|
| Docker Desktop + Compose | Repeatable Windows local runtime | Installed; Spark limit 4 CPU / 8 GB, separate dashboard limit 1 CPU / 2 GB. |
| Apache Spark 4.3.0 / PySpark 4.3.0 | Batch transformation, validation, aggregation and scaling experiments | Selected; local mode on one computer. |
| Python 3.10 | Acquisition, pipeline and dashboard code | Provided inside container; no separate Windows Python install. |
| Java 21 | JVM required by Spark | Provided inside container; no separate Java application. |
| Parquet | Source and Silver/Gold analytical storage | Selected; CSV only for one controlled format comparison. |
| DuckDB | Local SQL over Gold Parquet | Implemented as the dashboard query layer; validates the four Gold schemas and returns aggregates only. |
| Streamlit | Display Gold aggregates | Implemented in a separate Compose service, bound to localhost port 8501; Gold is mounted read-only. |
| Git | Source/docs versioning | Existing local repository on `main`, tracking `origin/main`; current work remains uncommitted. |

The host `python` command resolves to a Microsoft Store execution alias and is not used. Python and Java were verified inside the running Docker container. The project runner should keep these runtime checks containerized.

HDFS/YARN, Kafka, Hive, NiFi, multi-node cluster orchestration and ML are excluded because they do not answer the research questions and add load beyond this single-machine study.

## Reproducibility pins

- Image: `apache/spark:4.3.0-java21-python3`
- Observed runtime: Spark 4.3.0, PySpark 4.3.0, Java 21.0.13, Python 3.10.12
- Spark container limit: 4 CPU / 8 GB RAM; dashboard container limit: 1 CPU / 2 GB RAM
- Dataset: TLC Yellow Taxi, Jan–Dec 2024, plus official taxi-zone lookup; exact URLs, acquisition date, bytes, checksums and physical schema to record at download.
