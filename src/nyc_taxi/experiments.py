"""Controlled local-Spark workload and storage-format experiments."""

from __future__ import annotations

import argparse
import json
import platform
import shutil
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pyspark
from pyspark import StorageLevel
from pyspark.sql import DataFrame, SparkSession, functions as F
from pyspark.sql.types import DoubleType, FloatType

from nyc_taxi.gold_etl import (
    DEFAULT_SILVER_ROOT,
    METRICS_DIR,
    TIME_KEYS,
    PICKUP_ZONE_KEYS,
    DROPOFF_ZONE_KEYS,
    _demand_metrics,
)


ROOT = Path(__file__).resolve().parents[2]
TEMP_ROOT = ROOT / "data" / "benchmark_tmp"
YEAR = 2024
WORKLOAD_MONTHS = {
    "1_month": [1],
    "3_months": [1, 2, 3],
    "6_months": [1, 2, 3, 4, 5, 6],
    "12_months": list(range(1, 13)),
}
DEMAND_GROUPS = {
    "demand_by_time": TIME_KEYS,
    "demand_by_pickup_zone": PICKUP_ZONE_KEYS,
    "demand_by_dropoff_zone": DROPOFF_ZONE_KEYS,
}
DEMAND_INPUT_COLUMNS = list(
    dict.fromkeys(
        TIME_KEYS
        + PICKUP_ZONE_KEYS[len(TIME_KEYS):]
        + DROPOFF_ZONE_KEYS[len(TIME_KEYS):]
        + [
            "trip_distance",
            "trip_duration_minutes",
            "passenger_count",
            "fare_amount",
            "tip_amount",
            "total_amount",
        ]
    )
)
SUMMARY_COLUMNS = [
    "total_trip_distance_miles",
    "total_trip_duration_minutes",
    "reported_passenger_count",
    "total_fare_amount",
    "total_tip_amount",
    "total_amount",
]
METRIC_FIELDS = {
    "elapsed_wall_seconds",
    "input_rows",
    "input_bytes",
    "input_file_count",
    "input_load_seconds",
    "aggregation_write_seconds",
    "output_validation_seconds",
    "output_rows",
    "output_bytes",
    "output_file_count",
    "spark_master",
    "spark_configuration",
    "container_limits",
    "runtime_versions",
    "repetition",
    "cache_state",
    "spark_session_start_seconds",
}


class BenchmarkBlocked(RuntimeError):
    """Raised when an experiment cannot safely run with available inputs/resources."""


def select_workload_months(workload: str) -> list[int]:
    try:
        return list(WORKLOAD_MONTHS[workload])
    except KeyError as exc:
        raise ValueError(f"Unknown workload {workload!r}; choose from {sorted(WORKLOAD_MONTHS)}") from exc


def silver_partition(silver_root: Path, month: int) -> Path:
    if month not in range(1, 13):
        raise ValueError(f"Month must be in 1..12, got {month}")
    return silver_root / f"year={YEAR}" / f"month={month:02d}" / "accepted"


def _parquet_files(path: Path) -> list[Path]:
    return sorted(item for item in path.rglob("*.parquet") if item.is_file())


def _artifact_size(path: Path, suffix: str) -> tuple[int, int]:
    files = [item for item in path.rglob(f"*{suffix}") if item.is_file()]
    return sum(item.stat().st_size for item in files), len(files)


def _validate_inputs(silver_root: Path, months: list[int]) -> None:
    missing = [str(silver_partition(silver_root, month)) for month in months
               if not silver_partition(silver_root, month).is_dir()]
    if missing:
        raise BenchmarkBlocked(f"Required Silver accepted partitions are missing: {missing}")
    empty = [str(path) for month in months
             for path in [_parquet_files(silver_partition(silver_root, month))]
             if not path]
    if empty:
        raise BenchmarkBlocked(f"Silver accepted partitions contain no Parquet files: {empty}")


def _disk_preflight(path: Path, required_bytes: int) -> dict[str, int]:
    usage = shutil.disk_usage(path)
    if usage.free < required_bytes:
        raise BenchmarkBlocked(
            f"Insufficient free disk space at {path}: need at least {required_bytes} bytes, "
            f"available {usage.free} bytes."
        )
    return {"free_bytes_before_run": usage.free, "required_free_bytes": required_bytes}


def validate_runtime_capacity(master: str, cpu_limit: float | None, memory_limit_bytes: int | None) -> None:
    if master != "local[4]":
        raise BenchmarkBlocked(f"Expected Spark master local[4], observed {master!r}.")
    if cpu_limit is None or cpu_limit < 4:
        raise BenchmarkBlocked(f"Expected at least 4 container CPUs, observed {cpu_limit!r}.")
    minimum_memory = int(7.5 * 1024**3)
    if memory_limit_bytes is None or memory_limit_bytes < minimum_memory:
        raise BenchmarkBlocked(
            f"Expected approximately 8 GiB container memory, observed {memory_limit_bytes!r} bytes."
        )


def _read_cgroup_limits() -> dict[str, float | int | None]:
    cpu_limit: float | None = None
    memory_limit_bytes: int | None = None
    cpu_max = Path("/sys/fs/cgroup/cpu.max")
    memory_max = Path("/sys/fs/cgroup/memory.max")
    try:
        quota, period = cpu_max.read_text(encoding="ascii").strip().split()
        if quota != "max":
            cpu_limit = int(quota) / int(period)
    except (OSError, ValueError, ZeroDivisionError):
        quota_path = Path("/sys/fs/cgroup/cpu/cpu.cfs_quota_us")
        period_path = Path("/sys/fs/cgroup/cpu/cpu.cfs_period_us")
        try:
            quota_value = int(quota_path.read_text(encoding="ascii").strip())
            period_value = int(period_path.read_text(encoding="ascii").strip())
            if quota_value > 0 and period_value > 0:
                cpu_limit = quota_value / period_value
        except (OSError, ValueError, ZeroDivisionError):
            pass
    try:
        raw_memory = memory_max.read_text(encoding="ascii").strip()
        if raw_memory != "max":
            memory_limit_bytes = int(raw_memory)
    except (OSError, ValueError):
        pass
    return {"cpu_limit": cpu_limit, "memory_limit_bytes": memory_limit_bytes}


def _spark_configuration(spark: SparkSession) -> dict[str, str]:
    context_config = spark.sparkContext.getConf()
    result = {
        "spark.master": spark.sparkContext.master,
        "spark.driver.memory": context_config.get("spark.driver.memory", "<unset>"),
        "spark.sql.shuffle.partitions": spark.conf.get("spark.sql.shuffle.partitions"),
        "spark.sql.session.timeZone": spark.conf.get("spark.sql.session.timeZone"),
        "spark.sql.adaptive.enabled": spark.conf.get("spark.sql.adaptive.enabled"),
        "spark.sql.parquet.mergeSchema": spark.conf.get("spark.sql.parquet.mergeSchema"),
    }
    return result


def _runtime_versions(spark: SparkSession) -> dict[str, str]:
    result = {
        "spark": spark.version,
        "pyspark": pyspark.__version__,
        "python": platform.python_version(),
        "java": spark.sparkContext._jvm.java.lang.System.getProperty("java.version"),
        "platform": platform.platform(),
    }
    return result


def _environment(spark: SparkSession, session_start_seconds: float) -> dict[str, Any]:
    limits = _read_cgroup_limits()
    master = spark.sparkContext.master
    validate_runtime_capacity(master, limits["cpu_limit"], limits["memory_limit_bytes"])
    configuration = _spark_configuration(spark)
    if configuration["spark.sql.shuffle.partitions"] != "8":
        raise BenchmarkBlocked(
            "Expected spark.sql.shuffle.partitions=8 to match the approved Gold workload; "
            f"observed {configuration['spark.sql.shuffle.partitions']!r}."
        )
    return {
        "spark_master": master,
        "spark_configuration": configuration,
        "container_limits": limits,
        "runtime_versions": _runtime_versions(spark),
        "spark_session_start_seconds": round(session_start_seconds, 3),
        "jvm_session_behavior": "One Spark/JVM session per script invocation, reused across repetitions.",
    }


def _new_run_directory(parent: Path, label: str) -> Path:
    parent.mkdir(parents=True, exist_ok=True)
    run_directory = parent / f"phase4-{label}-{uuid.uuid4().hex}"
    run_directory.mkdir(exist_ok=False)
    return run_directory


def _cleanup_run_directory(run_directory: Path) -> None:
    resolved_root = TEMP_ROOT.resolve()
    resolved_run = run_directory.resolve()
    if resolved_run.parent != resolved_root or not resolved_run.name.startswith("phase4-"):
        raise ValueError(f"Refusing to clean path outside this benchmark's unique temporary directory: {resolved_run}")
    if resolved_run.exists():
        shutil.rmtree(resolved_run)


def _write_metrics(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    temporary_path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    temporary_path.replace(path)


def _input_paths(silver_root: Path, months: list[int]) -> list[Path]:
    return [silver_partition(silver_root, month) for month in months]


def _input_artifact_info(paths: list[Path], suffix: str) -> tuple[int, int]:
    files = [item for path in paths for item in path.rglob(f"*{suffix}") if item.is_file()]
    return sum(item.stat().st_size for item in files), len(files)


def _demand_input_frame(frame: DataFrame) -> DataFrame:
    missing = sorted(set(DEMAND_INPUT_COLUMNS) - set(frame.columns))
    if missing:
        raise ValueError(f"Silver input is missing Gold-demand columns: {missing}")
    return frame.select(*DEMAND_INPUT_COLUMNS)


def _summary_values(frame: DataFrame) -> dict[str, int | float | None]:
    expressions = [
        F.count(F.lit(1)).cast("long").alias("output_rows"),
        F.sum("trip_count").cast("long").alias("trip_count_sum"),
    ]
    expressions.extend(F.sum(F.col(column)).alias(column) for column in SUMMARY_COLUMNS)
    row = frame.agg(*expressions).first()
    values: dict[str, int | float | None] = {"output_rows": int(row["output_rows"])}
    for column in SUMMARY_COLUMNS:
        value = row[column]
        values[column] = None if value is None else float(value)
    values["trip_count_sum"] = int(row["trip_count_sum"] or 0)
    return values


def compare_aggregate_frames(left: DataFrame, right: DataFrame, keys: list[str]) -> dict[str, Any]:
    if left.schema != right.schema:
        return {
            "schema_match": False,
            "mismatched_rows": None,
            "passed": False,
            "detail": "Aggregate schemas differ.",
        }
    left_alias, right_alias = left.alias("left"), right.alias("right")
    joined = left_alias.join(right_alias, on=keys, how="full_outer")
    conditions = [F.col("left.trip_count").isNull() | F.col("right.trip_count").isNull()]
    for field in left.schema.fields:
        if field.name in keys:
            continue
        left_value, right_value = F.col(f"left.{field.name}"), F.col(f"right.{field.name}")
        if isinstance(field.dataType, (DoubleType, FloatType)):
            tolerance = F.greatest(F.lit(1e-8), F.abs(left_value) * F.lit(1e-12))
            different = (
                left_value.isNull() != right_value.isNull()
            ) | (
                left_value.isNotNull()
                & right_value.isNotNull()
                & (F.abs(left_value - right_value) > tolerance)
            )
        else:
            different = ~left_value.eqNullSafe(right_value)
        conditions.append(different)
    mismatch_expression = conditions[0]
    for condition in conditions[1:]:
        mismatch_expression = mismatch_expression | condition
    mismatched_rows = joined.where(mismatch_expression).count()
    return {
        "schema_match": True,
        "mismatched_rows": int(mismatched_rows),
        "passed": mismatched_rows == 0,
        "double_tolerance": "max(1e-8 absolute, 1e-12 relative)",
    }


def _run_aggregation(
    spark: SparkSession,
    input_path: str | list[str],
    input_format: str,
    input_bytes: int,
    input_file_count: int,
    output_root: Path,
    months: list[int],
    repetition: int,
    environment: dict[str, Any],
    cache_state: str,
    csv_schema: Any = None,
) -> dict[str, Any]:
    run_started = time.perf_counter()
    read_started = time.perf_counter()
    reader = spark.read
    if input_format == "csv":
        if csv_schema is None:
            raise ValueError("CSV benchmarks require an explicit Silver schema.")
        frame = (
            reader.schema(csv_schema)
            .option("header", "true")
            .option("mode", "FAILFAST")
            .csv(input_path)
        )
    elif input_format == "parquet":
        frame = reader.parquet(input_path) if isinstance(input_path, str) else reader.parquet(*input_path)
    else:
        raise ValueError(f"Unsupported input format {input_format!r}.")

    frame = _demand_input_frame(frame).persist(StorageLevel.DISK_ONLY)
    try:
        input_rows = int(frame.count())
        input_load_seconds = time.perf_counter() - read_started
        if input_rows <= 0:
            raise BenchmarkBlocked(f"{input_format} input contains no rows for months {months}.")

        aggregation_started = time.perf_counter()
        output_paths: dict[str, Path] = {}
        for name, keys in DEMAND_GROUPS.items():
            path = output_root / name
            _demand_metrics(frame, keys).write.mode("errorifexists").parquet(str(path))
            output_paths[name] = path
        aggregation_write_seconds = time.perf_counter() - aggregation_started

        validation_started = time.perf_counter()
        output_details: dict[str, Any] = {}
        total_output_rows = 0
        total_output_bytes = 0
        total_output_files = 0
        for name, keys in DEMAND_GROUPS.items():
            output = spark.read.parquet(str(output_paths[name]))
            output_rows = int(output.count())
            summary = _summary_values(output)
            output_bytes, output_file_count = _artifact_size(output_paths[name], ".parquet")
            if summary["trip_count_sum"] != input_rows:
                raise RuntimeError(
                    f"{name} does not reconcile for {input_format} months {months}: "
                    f"{summary['trip_count_sum']} != {input_rows}"
                )
            total_output_rows += output_rows
            total_output_bytes += output_bytes
            total_output_files += output_file_count
            output_details[name] = {
                "rows": output_rows,
                "bytes": output_bytes,
                "parquet_part_file_count": output_file_count,
                "schema": [
                    {"name": field.name, "type": field.dataType.simpleString()}
                    for field in output.schema.fields
                ],
                "summary_measures": summary,
                "silver_trip_count_reconciles": summary["trip_count_sum"] == input_rows,
            }
        output_validation_seconds = time.perf_counter() - validation_started
        elapsed = time.perf_counter() - run_started
        result = {
            "status": "PASS",
            "input_format": input_format,
            "months": months,
            "repetition": repetition,
            "cache_state": cache_state,
            "input_rows": input_rows,
            "input_bytes": input_bytes,
            "input_file_count": input_file_count,
            "input_load_seconds": round(input_load_seconds, 3),
            "aggregation_write_seconds": round(aggregation_write_seconds, 3),
            "output_validation_seconds": round(output_validation_seconds, 3),
            "elapsed_wall_seconds": round(elapsed, 3),
            "output_rows": total_output_rows,
            "output_bytes": total_output_bytes,
            "output_file_count": total_output_files,
            "outputs": output_details,
            "spark_master": environment["spark_master"],
            "spark_configuration": environment["spark_configuration"],
            "container_limits": environment["container_limits"],
            "runtime_versions": environment["runtime_versions"],
            "spark_session_start_seconds": environment["spark_session_start_seconds"],
            "input_schema_mode": (
                "Silver Parquet schema projected to common demand columns"
                if input_format == "parquet"
                else "explicit common demand-column schema copied from projected Parquet"
            ),
        }
        validate_run_metrics(result)
        return result
    finally:
        frame.unpersist(blocking=True)


def _cache_state(repetition: int, workload: str, input_format: str | None = None) -> str:
    format_note = f" {input_format} source" if input_format else ""
    if repetition == 1:
        return (
            f"Spark DataFrame cache starts empty and is populated for this repetition; "
            f"OS/page cache is uncontrolled. First measured{format_note} read for {workload}; "
            "overlapping prior workloads may already have touched these months."
        )
    return (
        f"Spark DataFrame cache starts empty after prior repetition was unpersisted; "
        f"OS/page cache is uncontrolled and may be warm for{format_note} {workload}. "
        "No OS cache flush was attempted."
    )


def _statistics(values: list[float]) -> dict[str, float]:
    ordered = sorted(values)
    middle = len(ordered) // 2
    median = ordered[middle] if len(ordered) % 2 else (ordered[middle - 1] + ordered[middle]) / 2
    return {
        "mean": round(sum(ordered) / len(ordered), 3),
        "median": round(median, 3),
        "min": round(ordered[0], 3),
        "max": round(ordered[-1], 3),
    }


def _metrics_template(experiment: str, repetitions: int) -> dict[str, Any]:
    return {
        "experiment": experiment,
        "status": "RUNNING",
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "methodology": {
            "execution": "Apache Spark local single-machine; no distributed cluster claim.",
            "repetitions_requested": repetitions,
            "spark_cache": "Input DataFrames use DISK_ONLY within a repetition and are unpersisted afterward to avoid retaining trip-level rows in the local JVM heap.",
            "os_page_cache": "Not controlled or flushed; first/subsequent reads are labeled with cache uncertainty.",
            "session_start": "One Spark session/JVM is started per command and reused across repetitions; startup is measured separately.",
        },
        "runs": [],
    }


def _write_failure(metrics_path: Path, payload: dict[str, Any], status: str, error: Exception) -> None:
    payload["status"] = status
    payload["error"] = f"{type(error).__name__}: {error}"
    payload["completed_at_utc"] = datetime.now(timezone.utc).isoformat()
    _write_metrics(metrics_path, payload)


def validate_run_metrics(run: dict[str, Any]) -> None:
    missing = sorted(METRIC_FIELDS - set(run))
    if missing:
        raise ValueError(f"Benchmark run metrics are missing required fields: {missing}")


def run_scaling_experiment(
    spark: SparkSession,
    silver_root: Path,
    repetitions: int,
    environment: dict[str, Any],
    metrics_path: Path,
) -> dict[str, Any]:
    suite_started = time.perf_counter()
    payload = _metrics_template("Silver accepted -> Gold-equivalent demand aggregation", repetitions)
    payload["workload_selection"] = {name: months for name, months in WORKLOAD_MONTHS.items()}
    payload["input_layer"] = "Existing Silver accepted Parquet only; acquisition, Silver ETL, and Gold ETL are excluded."
    payload["aggregation"] = (
        "Same three Gold demand aggregations and measure formulas, grouped by pickup time, pickup zone, and "
        "drop-off zone. This is an aggregation benchmark, not an end-to-end pipeline rerun."
    )
    payload["environment"] = environment
    _write_metrics(metrics_path, payload)
    run_directory: Path | None = None
    try:
        all_months = list(range(1, 13))
        _validate_inputs(silver_root, all_months)
        source_paths = _input_paths(silver_root, all_months)
        input_bytes, _ = _input_artifact_info(source_paths, ".parquet")
        required_bytes = max(2 * 1024**3, input_bytes * 2 + 512 * 1024**2)
        payload["disk_preflight"] = _disk_preflight(silver_root, required_bytes)
        run_directory = _new_run_directory(TEMP_ROOT, "scaling")

        workload_summaries = []
        for workload, months in WORKLOAD_MONTHS.items():
            paths = [str(path) for path in _input_paths(silver_root, months)]
            actual_input_bytes, input_file_count = _input_artifact_info(
                _input_paths(silver_root, months), ".parquet"
            )
            workload_runs = []
            for repetition in range(1, repetitions + 1):
                output_root = run_directory / workload / f"rep-{repetition:02d}"
                result = _run_aggregation(
                    spark=spark,
                    input_path=paths,
                    input_format="parquet",
                    input_bytes=actual_input_bytes,
                    input_file_count=input_file_count,
                    output_root=output_root,
                    months=months,
                    repetition=repetition,
                    environment=environment,
                    cache_state=_cache_state(repetition, workload),
                )
                workload_runs.append(result)
                payload["runs"].append({"workload": workload, **result})
                _write_metrics(metrics_path, payload)
                print(
                    f"SCALING workload={workload} repetition={repetition}/{repetitions} "
                    f"input_rows={result['input_rows']} output_rows={result['output_rows']} "
                    f"elapsed={result['elapsed_wall_seconds']:.3f}s",
                    flush=True,
                )
            workload_summaries.append(
                {
                    "workload": workload,
                    "months": months,
                    "input_rows": workload_runs[0]["input_rows"],
                    "input_bytes": actual_input_bytes,
                    "repetitions_completed": len(workload_runs),
                    "elapsed_wall_seconds": _statistics([run["elapsed_wall_seconds"] for run in workload_runs]),
                    "output_rows": workload_runs[0]["output_rows"],
                    "output_bytes": workload_runs[0]["output_bytes"],
                    "output_file_count": workload_runs[0]["output_file_count"],
                    "status": (
                        "PASS" if len(workload_runs) == repetitions and repetitions >= 3
                        else "SAMPLE ONLY" if len(workload_runs) == repetitions
                        else "NOT RUN"
                    ),
                }
            )
        payload["workload_summaries"] = workload_summaries
        payload["suite_elapsed_seconds"] = round(time.perf_counter() - suite_started, 3)
        payload["suite_elapsed_scope"] = "Includes workload setup and all measured repetitions; excludes Spark/JVM startup/shutdown and temporary-file cleanup."
        payload["status"] = (
            "PASS" if all(item["status"] == "PASS" for item in workload_summaries)
            else "SAMPLE ONLY" if all(item["status"] == "SAMPLE ONLY" for item in workload_summaries)
            else "NOT RUN"
        )
        payload["completed_at_utc"] = datetime.now(timezone.utc).isoformat()
        _write_metrics(metrics_path, payload)
        return payload
    except BenchmarkBlocked as exc:
        _write_failure(metrics_path, payload, "BLOCKED", exc)
        raise
    except Exception as exc:
        _write_failure(metrics_path, payload, "FAIL", exc)
        raise
    finally:
        if run_directory is not None:
            _cleanup_run_directory(run_directory)


def _compare_output_sets(
    spark: SparkSession, left_paths: dict[str, Path], right_paths: dict[str, Path]
) -> dict[str, Any]:
    comparisons: dict[str, Any] = {}
    for name, keys in DEMAND_GROUPS.items():
        left, right = spark.read.parquet(str(left_paths[name])), spark.read.parquet(str(right_paths[name]))
        comparisons[name] = compare_aggregate_frames(left, right, keys)
    return {
        "outputs": comparisons,
        "passed": all(result["passed"] for result in comparisons.values()),
    }


def run_format_experiment(
    spark: SparkSession,
    silver_root: Path,
    repetitions: int,
    environment: dict[str, Any],
    metrics_path: Path,
) -> dict[str, Any]:
    suite_started = time.perf_counter()
    payload = _metrics_template("January Silver accepted CSV vs Parquet read and aggregation", repetitions)
    payload["fixed_month"] = "2024-01"
    payload["input_layer"] = "Common demand-column projection from January Silver accepted Parquet; projected CSV and Parquet inputs are staged temporarily."
    payload["aggregation"] = (
        "The same three Gold demand aggregations and measure formulas are applied to the same January accepted rows."
    )
    payload["schema_contract"] = (
        "Both input formats contain the same Gold-demand column projection from January Silver accepted. "
        "CSV is read using the explicit projected Parquet schema; inference is disabled."
    )
    payload["environment"] = environment
    payload["comparison"] = {"status": "NOT RUN"}
    _write_metrics(metrics_path, payload)
    run_directory: Path | None = None
    try:
        _validate_inputs(silver_root, [1])
        january_path = silver_partition(silver_root, 1)
        source_silver_bytes, source_silver_file_count = _input_artifact_info([january_path], ".parquet")
        required_bytes = max(2 * 1024**3, source_silver_bytes * 12 + 512 * 1024**2)
        payload["disk_preflight"] = _disk_preflight(silver_root, required_bytes)
        run_directory = _new_run_directory(TEMP_ROOT, "format")

        input_preparation_started = time.perf_counter()
        january_silver = _demand_input_frame(
            spark.read.parquet(str(january_path))
        ).persist(StorageLevel.DISK_ONLY)
        try:
            source_rows = int(january_silver.count())
            schema = january_silver.schema
            parquet_directory = run_directory / "january_silver_demand_parquet"
            parquet_started = time.perf_counter()
            january_silver.write.mode("errorifexists").parquet(str(parquet_directory))
            parquet_generation_seconds = time.perf_counter() - parquet_started
            csv_directory = run_directory / "january_silver_demand_csv"
            csv_started = time.perf_counter()
            january_silver.write.mode("errorifexists").option("header", "true").csv(str(csv_directory))
            csv_generation_seconds = time.perf_counter() - csv_started
        finally:
            january_silver.unpersist(blocking=True)
        input_preparation_seconds = time.perf_counter() - input_preparation_started
        parquet_bytes, parquet_file_count = _artifact_size(parquet_directory, ".parquet")
        csv_bytes, csv_file_count = _artifact_size(csv_directory, ".csv")
        payload["csv_generation"] = {
            "source": "Common Gold-demand column projection from January Silver accepted Parquet",
            "elapsed_seconds": round(csv_generation_seconds, 3),
            "source_row_count": source_rows,
            "bytes": csv_bytes,
            "data_file_count": csv_file_count,
            "temporary_path": str(csv_directory.relative_to(ROOT)).replace("\\", "/"),
            "schema_mode": "explicit common demand-column schema; inference disabled",
            "cleanup": "Temporary CSV, projected Parquet, and aggregate outputs are removed after final metrics are written.",
        }
        payload["input_preparation"] = {
            "original_silver_parquet_bytes": source_silver_bytes,
            "original_silver_parquet_data_file_count": source_silver_file_count,
            "projected_parquet_generation_seconds": round(parquet_generation_seconds, 3),
            "csv_generation_seconds": round(csv_generation_seconds, 3),
            "total_source_read_and_format_preparation_seconds": round(input_preparation_seconds, 3),
            "rows": source_rows,
            "common_columns": DEMAND_INPUT_COLUMNS,
            "same_projected_silver_rows_and_columns_for_both_formats": True,
        }
        payload["input_formats"] = {
            "parquet": {
                "bytes": parquet_bytes,
                "data_file_count": parquet_file_count,
                "schema_mode": "physical schema of projected January Silver Parquet",
                "temporary_path": str(parquet_directory.relative_to(ROOT)).replace("\\", "/"),
            },
            "csv": {
                "bytes": csv_bytes,
                "data_file_count": csv_file_count,
                "schema_mode": "explicit projected-Silver schema; no inference",
            },
        }
        _write_metrics(metrics_path, payload)

        paired_runs = []
        for repetition in range(1, repetitions + 1):
            format_order = ["parquet", "csv"] if repetition % 2 else ["csv", "parquet"]
            repetition_results: dict[str, Any] = {}
            repetition_paths: dict[str, dict[str, Path]] = {}
            for input_format in format_order:
                result_root = run_directory / "comparison_runs" / f"rep-{repetition:02d}-{input_format}"
                if input_format == "parquet":
                    path: str | list[str] = str(parquet_directory)
                    input_bytes, file_count, csv_schema = parquet_bytes, parquet_file_count, None
                else:
                    path = str(csv_directory)
                    input_bytes, file_count, csv_schema = csv_bytes, csv_file_count, schema
                result = _run_aggregation(
                    spark=spark,
                    input_path=path,
                    input_format=input_format,
                    input_bytes=input_bytes,
                    input_file_count=file_count,
                    output_root=result_root,
                    months=[1],
                    repetition=repetition,
                    environment=environment,
                    cache_state=_cache_state(repetition, "format comparison", input_format),
                    csv_schema=csv_schema,
                )
                repetition_results[input_format] = result
                repetition_paths[input_format] = {
                    name: result_root / name for name in DEMAND_GROUPS
                }
                payload["runs"].append(result)
                _write_metrics(metrics_path, payload)
                print(
                    f"FORMAT format={input_format} repetition={repetition}/{repetitions} "
                    f"input_rows={result['input_rows']} read={result['input_load_seconds']:.3f}s "
                    f"aggregation={result['aggregation_write_seconds']:.3f}s "
                    f"elapsed={result['elapsed_wall_seconds']:.3f}s",
                    flush=True,
                )
            output_comparison = _compare_output_sets(
                spark,
                repetition_paths["parquet"],
                repetition_paths["csv"],
            )
            run_pair = {
                "repetition": repetition,
                "input_rows_match": repetition_results["parquet"]["input_rows"]
                == repetition_results["csv"]["input_rows"],
                "output_rows_match": repetition_results["parquet"]["output_rows"]
                == repetition_results["csv"]["output_rows"],
                "output_bytes": {
                    name: {
                        input_format: repetition_results[input_format]["outputs"][name]["bytes"]
                        for input_format in ("parquet", "csv")
                    }
                    for name in DEMAND_GROUPS
                },
                "aggregation_equality": output_comparison,
                "passed": (
                    repetition_results["parquet"]["input_rows"]
                    == repetition_results["csv"]["input_rows"]
                    and repetition_results["parquet"]["output_rows"]
                    == repetition_results["csv"]["output_rows"]
                    and output_comparison["passed"]
                ),
            }
            paired_runs.append(run_pair)
            payload["comparison"] = {
                "status": (
                    "PASS" if all(item["passed"] for item in paired_runs) and repetitions >= 3
                    else "SAMPLE ONLY" if all(item["passed"] for item in paired_runs)
                    else "FAIL"
                ),
                "aggregation_equality_passed": all(item["passed"] for item in paired_runs),
                "paired_repetitions": paired_runs,
            }
            _write_metrics(metrics_path, payload)
        by_format = {
            input_format: {
                "input_bytes": payload["input_formats"][input_format]["bytes"],
                "input_file_count": payload["input_formats"][input_format]["data_file_count"],
                "input_load_seconds": _statistics([
                    run["input_load_seconds"] for run in payload["runs"]
                    if run["input_format"] == input_format
                ]),
                "aggregation_write_seconds": _statistics([
                    run["aggregation_write_seconds"] for run in payload["runs"]
                    if run["input_format"] == input_format
                ]),
                "output_validation_seconds": _statistics([
                    run["output_validation_seconds"] for run in payload["runs"]
                    if run["input_format"] == input_format
                ]),
                "elapsed_wall_seconds": _statistics([
                    run["elapsed_wall_seconds"] for run in payload["runs"]
                    if run["input_format"] == input_format
                ]),
            }
            for input_format in ("parquet", "csv")
        }
        payload["format_summaries"] = by_format
        all_pairs_passed = all(item["passed"] for item in paired_runs) and len(payload["runs"]) == repetitions * 2
        payload["status"] = (
            "PASS" if all_pairs_passed and repetitions >= 3
            else "SAMPLE ONLY" if all_pairs_passed
            else "FAIL"
        )
        payload["suite_elapsed_seconds"] = round(time.perf_counter() - suite_started, 3)
        payload["suite_elapsed_scope"] = "Includes CSV setup, all paired repetitions, and equality checks; excludes Spark/JVM startup/shutdown and temporary-file cleanup."
        payload["completed_at_utc"] = datetime.now(timezone.utc).isoformat()
        _write_metrics(metrics_path, payload)
        if payload["status"] == "FAIL":
            raise RuntimeError("CSV/Parquet comparison did not reconcile; see saved metrics.")
        return payload
    except BenchmarkBlocked as exc:
        _write_failure(metrics_path, payload, "BLOCKED", exc)
        raise
    except Exception as exc:
        _write_failure(metrics_path, payload, "FAIL", exc)
        raise
    finally:
        if run_directory is not None:
            _cleanup_run_directory(run_directory)


def _spark_session() -> tuple[SparkSession, float]:
    started = time.perf_counter()
    spark = (
        SparkSession.builder.appName("nyc-taxi-phase4-experiments")
        .master("local[4]")
        .config("spark.driver.memory", "4g")
        .config("spark.sql.shuffle.partitions", "8")
        .config("spark.sql.session.timeZone", "America/New_York")
        .config("spark.ui.enabled", "false")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")
    return spark, time.perf_counter() - started


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--scaling", action="store_true", help="Run fixed 1/3/6/12-month workloads.")
    mode.add_argument("--format-comparison", action="store_true", help="Compare January CSV and Parquet.")
    parser.add_argument("--repetitions", type=int, default=3)
    parser.add_argument("--silver-root", type=Path, default=DEFAULT_SILVER_ROOT)
    args = parser.parse_args()
    if args.repetitions < 1:
        parser.error("--repetitions must be at least 1.")

    metrics_path = METRICS_DIR / (
        "phase4_scaling_experiment.json"
        if args.scaling
        else "phase4_format_comparison.json"
    )
    payload = _metrics_template(
        "Silver accepted -> Gold-equivalent demand aggregation"
        if args.scaling
        else "January Silver accepted CSV vs Parquet read and aggregation",
        args.repetitions,
    )
    _write_metrics(metrics_path, payload)
    spark: SparkSession | None = None
    try:
        spark, startup_seconds = _spark_session()
        environment = _environment(spark, startup_seconds)
        if args.scaling:
            run_scaling_experiment(spark, args.silver_root.resolve(), args.repetitions, environment, metrics_path)
        else:
            run_format_experiment(spark, args.silver_root.resolve(), args.repetitions, environment, metrics_path)
        return 0
    except BenchmarkBlocked as exc:
        try:
            saved_payload = json.loads(metrics_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            saved_payload = payload
        if saved_payload.get("status") == "RUNNING":
            _write_failure(metrics_path, saved_payload, "BLOCKED", exc)
        print(f"BLOCKED: {exc}", file=sys.stderr, flush=True)
        return 2
    except Exception as exc:
        try:
            saved_payload = json.loads(metrics_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            saved_payload = payload
        if saved_payload.get("status") == "RUNNING":
            _write_failure(metrics_path, saved_payload, "FAIL", exc)
        print(f"FAIL: {type(exc).__name__}: {exc}", file=sys.stderr, flush=True)
        return 1
    finally:
        if spark is not None:
            spark.stop()


if __name__ == "__main__":
    raise SystemExit(main())
