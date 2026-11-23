# Docker Development Environment

**Status:** Installed and verified during Phase 1. Docker Desktop 4.100.0, WSL 3.0.5 and the Spark container are available. The daemon was started and the container runtime was rechecked before data acquisition/profile.

The Docker CLI reports version 29.9.3 and Docker Compose v5.7.1. Image `apache/spark:4.3.0-java21-python3` is used. During this phase, Java 21.0.13, Python 3.10.12 and Spark 4.3.0 were confirmed inside the running container; the source profile completed in `local[4]` mode.

## Runtime layout

The project uses the official Apache Spark image `apache/spark:4.3.0-java21-python3`. It supplies Spark, Java 21, and Python 3 in one Linux container. Compose adds Spark's bin directory to `PATH` and exposes the bundled PySpark and Py4J libraries through `PYTHONPATH`. The project uses Spark local mode, so this is a single-machine runtime and not a multi-node cluster. Python, Java, and Spark do not need separate Windows installations.

Compose mounts this workspace at `/workspace` and limits the Spark container to four CPUs and 8 GB RAM to leave resources for Windows. Source files are available in the container; raw and generated data directories are excluded from Docker build context by `.dockerignore`.

## Windows prerequisite

This computer runs Windows 11 Home. Docker Desktop on Windows Home uses Linux containers through WSL 2. The WSL and Virtual Machine Platform Windows features have been enabled, and WSL 3.0.5 is installed. Docker Desktop may be launched before compose commands if it is stopped. See the [Docker Desktop Windows installation guide](https://docs.docker.com/desktop/setup/install/windows-install/) and [WSL backend guide](https://docs.docker.com/desktop/features/wsl/).

## Start and use

With Docker Desktop running, start the container:

```powershell
docker compose up -d
docker compose exec spark bash
```

Inside the container, inspect the runtimes with:

```bash
java -version
python3 --version
spark-submit --version
```

Stop the container when finished:

```powershell
docker compose down
```

The first startup downloads the Spark image (about 770 MB compressed, depending on architecture and registry metadata); this project's image is already pulled.

## Resource notes

The compose service is idle until a command is run. Its CPU and memory limits apply to the container. The Spark application should use `local[*]` or a deliberately smaller local worker count and avoid loading the full trip history into driver memory.
