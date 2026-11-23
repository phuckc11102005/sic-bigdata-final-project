# Environment Report

**Inspected:** 2026-11-23. No software was installed in this phase. Docker Desktop was started because it was already installed and required by the approved project runtime.

## Workspace and Git

- Workspace: local project directory on `C:` (absolute user path omitted).
- The workspace was not a Git repository at phase start. A local `main` repository was initialized after source review and secret/large-file checks; no remote is configured.
- References and raw data are excluded from Git. The approved source scope is documented in `docs/PROJECT_PROPOSAL.md`.

## Machine resources

| Item | Observed |
|---|---|
| OS | Windows 11 Home Single Language, 64-bit, build 26300 |
| CPU | Intel Core i5-12450H, 8 cores / 12 logical processors |
| RAM | 15.7 GB visible to Windows |
| C: free space | 382,403,391,488 bytes (~356 GiB) at inspection |

## Runtime tools

| Tool | Observed |
|---|---|
| Docker CLI | 29.9.3 |
| Docker Compose | v5.7.1 |
| Docker Desktop | 4.100.0 (installed before this phase) |
| WSL | 3.0.5 (installed before this phase) |
| Docker image | `apache/spark:4.3.0-java21-python3` |
| Container Java | OpenJDK 21.0.13 |
| Container Python | 3.10.12 |
| Container Spark / PySpark | 4.3.0 / 4.3.0 |
| Container resource cap | 4 CPUs, 8 GB RAM |
| Host Python | Not usable; Microsoft Store execution alias only |
| Host Java | Not installed |
| Git | Installed, version 2.56.1.windows.1; repository not initialized yet |
| GitHub CLI | Installed, version 2.105.0; authentication not checked |
| Hadoop / Hive / host Spark | Not installed |

## Runtime verification

Docker daemon was initially stopped at this phase. Starting the existing Docker Desktop installation restored the Linux engine. `docker compose up -d` started the Spark service. Java, Python, Spark and PySpark version checks succeeded inside the container. The full 2024 source profile completed with Spark `local[4]`.

This is a single-machine Spark runtime. It does not demonstrate multi-node cluster execution or horizontal scaling.

## Commands executed in this phase

- PowerShell/CIM inspection of OS, CPU, memory, disk and tool availability.
- `docker --version`, `docker compose version`, `docker info --format '{{.ServerVersion}}'`.
- `docker compose up -d`, `docker compose ps`.
- Container checks for `java -version`, `python3 --version` and `spark-submit --version`.
- TLC downloads and Spark source profiling; exact output is recorded in the dataset manifest/profile and test logs.
