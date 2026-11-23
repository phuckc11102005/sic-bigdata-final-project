# Technology Stack

**Status:** Approved for the finalized project scope. Acquisition/profiling now run; analytics and dashboard remain pending.

| Technology | Role | Decision |
|---|---|---|
| Docker Desktop + Compose | Repeatable Windows local runtime | Installed; container resource cap is 4 CPU / 8 GB. |
| Apache Spark 4.3.0 / PySpark 4.3.0 | Batch transformation, validation, aggregation and scaling experiments | Selected; local mode on one computer. |
| Python 3.10 | Acquisition, pipeline and dashboard code | Provided inside container; no separate Windows Python install. |
| Java 21 | JVM required by Spark | Provided inside container; no separate Java application. |
| Parquet | Source and Silver/Gold analytical storage | Selected; CSV only for one controlled format comparison. |
| DuckDB | Local SQL over Gold Parquet | Selected as lightweight dashboard query layer. |
| Streamlit | Display Gold aggregates | Add after pipeline outputs exist. |
| Git | Source/docs versioning | Workspace is not currently a Git repository. |

The host `python` command resolves to a Microsoft Store execution alias and is not used. Python and Java were verified inside the running Docker container. The project runner should keep these runtime checks containerized.

HDFS/YARN, Kafka, Hive, NiFi, multi-node cluster orchestration and ML are excluded because they do not answer the research questions and add load beyond this single-machine study.

## Reproducibility pins

- Image: `apache/spark:4.3.0-java21-python3`
- Observed runtime: Spark 4.3.0, PySpark 4.3.0, Java 21.0.13, Python 3.10.12
- Container limit: 4 CPU / 8 GB RAM
- Dataset: TLC Yellow Taxi, Jan–Dec 2024, plus official taxi-zone lookup; exact URLs, acquisition date, bytes, checksums and physical schema to record at download.
