"""Silver-layer cleaning for the acquired NYC TLC Yellow Taxi data."""

from __future__ import annotations

import argparse
import json
import shutil
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pyspark.sql import DataFrame, SparkSession, functions as F
from pyspark.sql.types import IntegerType, StringType, StructField, StructType


ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data" / "raw" / "tlc_yellow_2024"
DEFAULT_OUTPUT_ROOT = ROOT / "data" / "silver"
METRICS_DIR = ROOT / "results" / "metrics"
SOURCE_TYPES = {
    "VendorID": "int",
    "tpep_pickup_datetime": "timestamp_ntz",
    "tpep_dropoff_datetime": "timestamp_ntz",
    "passenger_count": "bigint",
    "trip_distance": "double",
    "RatecodeID": "bigint",
    "store_and_fwd_flag": "string",
    "PULocationID": "int",
    "DOLocationID": "int",
    "payment_type": "bigint",
    "fare_amount": "double",
    "extra": "double",
    "mta_tax": "double",
    "tip_amount": "double",
    "tolls_amount": "double",
    "improvement_surcharge": "double",
    "total_amount": "double",
    "congestion_surcharge": "double",
    "Airport_fee": "double",
}

SOURCE_NAMES = {
    "VendorID": "vendor_id",
    "tpep_pickup_datetime": "pickup_datetime",
    "tpep_dropoff_datetime": "dropoff_datetime",
    "RatecodeID": "ratecode_id",
    "store_and_fwd_flag": "store_and_fwd_flag",
    "PULocationID": "pickup_location_id",
    "DOLocationID": "dropoff_location_id",
    "Airport_fee": "airport_fee",
}

ZONE_SCHEMA = StructType(
    [
        StructField("LocationID", IntegerType(), True),
        StructField("Borough", StringType(), True),
        StructField("Zone", StringType(), True),
        StructField("service_zone", StringType(), True),
    ]
)


def validate_source_schema(frame: DataFrame) -> None:
    observed = {field.name: field.dataType.simpleString() for field in frame.schema.fields}
    if observed != SOURCE_TYPES:
        missing = sorted(set(SOURCE_TYPES) - set(observed))
        unexpected = sorted(set(observed) - set(SOURCE_TYPES))
        changed = {
            name: {"expected": SOURCE_TYPES[name], "observed": observed[name]}
            for name in set(observed) & set(SOURCE_TYPES)
            if SOURCE_TYPES[name] != observed[name]
        }
        raise ValueError(
            "Source schema does not match the profiled 2024 contract: "
            f"missing={missing}, unexpected={unexpected}, changed={changed}"
        )


def add_quality_columns(frame: DataFrame, source_year: int, source_month: int) -> DataFrame:
    """Attach derived fields, reject reasons, and non-destructive anomaly flags."""
    duration_seconds = F.expr(
        "timestampdiff(SECOND, pickup_datetime, dropoff_datetime)"
    )
    month_start = F.lit(f"{source_year:04d}-{source_month:02d}-01").cast(
        "timestamp_ntz"
    )
    next_month_start = (
        F.add_months(F.to_date(month_start), 1).cast("timestamp_ntz")
    )
    frame = (
        frame.withColumn("source_year", F.lit(source_year).cast("int"))
        .withColumn("source_month", F.lit(source_month).cast("int"))
        .withColumn("pickup_date", F.to_date("pickup_datetime"))
        .withColumn("pickup_hour", F.hour("pickup_datetime").cast("int"))
        .withColumn("pickup_weekday", F.dayofweek("pickup_datetime").cast("int"))
        .withColumn(
            "trip_duration_minutes",
            (duration_seconds.cast("double") / F.lit(60.0)).cast("double"),
        )
    )

    reject_conditions = [
        (F.col("pickup_datetime").isNull(), "MISSING_PICKUP_DATETIME"),
        (F.col("dropoff_datetime").isNull(), "MISSING_DROPOFF_DATETIME"),
        (F.col("pickup_location_id").isNull(), "MISSING_PICKUP_ZONE"),
        (F.col("dropoff_location_id").isNull(), "MISSING_DROPOFF_ZONE"),
        (
            F.col("pickup_datetime").isNotNull()
            & ((F.col("pickup_datetime") < month_start) | (F.col("pickup_datetime") >= next_month_start)),
            "PICKUP_OUTSIDE_SOURCE_MONTH",
        ),
        (
            F.col("pickup_datetime").isNotNull()
            & F.col("dropoff_datetime").isNotNull()
            & (duration_seconds <= 0),
            "NONPOSITIVE_TRIP_DURATION",
        ),
        (F.col("trip_distance").isNull(), "MISSING_TRIP_DISTANCE"),
        (F.col("trip_distance") < 0, "NEGATIVE_TRIP_DISTANCE"),
        (F.col("pickup_zone_name").isNull(), "UNKNOWN_PICKUP_ZONE_ID"),
        (F.col("dropoff_zone_name").isNull(), "UNKNOWN_DROPOFF_ZONE_ID"),
    ]
    anomaly_conditions = [
        (F.col("trip_distance") == 0, "ZERO_TRIP_DISTANCE"),
        (F.col("trip_distance") > 100, "TRIP_DISTANCE_OVER_100_MILES"),
        (duration_seconds > 24 * 60 * 60, "TRIP_DURATION_OVER_24_HOURS"),
        (F.col("fare_amount") < 0, "NEGATIVE_FARE_AMOUNT"),
        (F.col("total_amount") < 0, "NEGATIVE_TOTAL_AMOUNT"),
    ]
    return (
        frame.withColumn("quality_reasons", _reason_array(reject_conditions))
        .withColumn("quality_flags", _reason_array(anomaly_conditions))
    )


def _reason_array(conditions: list[tuple[Any, str]]) -> Any:
    return F.filter(
        F.array(
            *[
                F.when(condition, F.lit(code)).otherwise(F.lit(None).cast("string"))
                for condition, code in conditions
            ]
        ),
        lambda value: value.isNotNull(),
    )


def _normalise_source(frame: DataFrame) -> DataFrame:
    for source_name, silver_name in SOURCE_NAMES.items():
        frame = frame.withColumnRenamed(source_name, silver_name)
    for name in ("vendor_id", "pickup_location_id", "dropoff_location_id"):
        frame = frame.withColumn(name, F.col(name).cast("int"))
    for name in ("passenger_count", "ratecode_id", "payment_type"):
        frame = frame.withColumn(name, F.col(name).cast("int"))
    frame = frame.withColumn(
        "store_and_fwd_flag", F.upper(F.trim(F.col("store_and_fwd_flag")))
    )
    return frame


def _enrich_zones(frame: DataFrame, zones: DataFrame) -> DataFrame:
    pickup_zones = zones.select(
        F.col("LocationID").alias("_pickup_zone_id"),
        F.col("Zone").alias("pickup_zone_name"),
        F.col("Borough").alias("pickup_borough"),
    )
    dropoff_zones = zones.select(
        F.col("LocationID").alias("_dropoff_zone_id"),
        F.col("Zone").alias("dropoff_zone_name"),
        F.col("Borough").alias("dropoff_borough"),
    )
    return (
        frame.join(
            pickup_zones,
            F.col("pickup_location_id") == F.col("_pickup_zone_id"),
            "left",
        )
        .drop("_pickup_zone_id")
        .join(
            dropoff_zones,
            F.col("dropoff_location_id") == F.col("_dropoff_zone_id"),
            "left",
        )
        .drop("_dropoff_zone_id")
    )


def _count_nulls(frame: DataFrame, columns: list[str]) -> dict[str, int]:
    if not columns:
        return {}
    values = frame.agg(
        *[
            F.sum(F.col(column).isNull().cast("long")).alias(column)
            for column in columns
        ]
    ).first()
    return {column: int(values[column] or 0) for column in columns}


def _count_codes(frame: DataFrame, column: str) -> dict[str, int]:
    rows = (
        frame.select(F.explode_outer(column).alias("code"))
        .filter(F.col("code").isNotNull())
        .groupBy("code")
        .count()
        .collect()
    )
    return {row["code"]: int(row["count"]) for row in rows}


def _schema(frame: DataFrame) -> list[dict[str, str]]:
    return [
        {"name": field.name, "type": field.dataType.simpleString()}
        for field in frame.schema.fields
    ]


def _parquet_bytes(path: Path) -> int:
    return sum(file.stat().st_size for file in path.rglob("*.parquet"))


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _load_zones(spark: SparkSession) -> DataFrame:
    path = RAW_DIR / "taxi_zone_lookup.csv"
    if not path.is_file():
        raise FileNotFoundError(f"Taxi-zone lookup not found: {path}")
    zones = (
        spark.read.option("header", True)
        .schema(ZONE_SCHEMA)
        .csv(str(path))
        .select(
            F.col("LocationID").cast("int"),
            F.trim(F.col("Borough")).alias("Borough"),
            F.trim(F.col("Zone")).alias("Zone"),
            F.trim(F.col("service_zone")).alias("service_zone"),
        )
    )
    duplicate_ids = zones.groupBy("LocationID").count().filter(F.col("count") > 1).count()
    if duplicate_ids:
        raise ValueError(f"Taxi-zone lookup contains {duplicate_ids} duplicate IDs")
    return zones


def process_month(
    spark: SparkSession,
    source_year: int,
    source_month: int,
    output_root: Path = DEFAULT_OUTPUT_ROOT,
) -> dict[str, Any]:
    started = time.perf_counter()
    source_path = RAW_DIR / f"yellow_tripdata_{source_year}-{source_month:02d}.parquet"
    if not source_path.is_file():
        raise FileNotFoundError(f"Source month not found: {source_path}")

    raw = spark.read.parquet(str(source_path))
    validate_source_schema(raw)
    source_columns = raw.columns
    source_rows = raw.count()
    distinct_raw = raw.dropDuplicates(source_columns)
    distinct_rows = distinct_raw.count()
    duplicate_rows = source_rows - distinct_rows
    duplicate_raw = raw.exceptAll(distinct_raw)

    zones = _load_zones(spark)
    normalised = _enrich_zones(_normalise_source(distinct_raw), zones)
    checked = add_quality_columns(normalised, source_year, source_month)
    accepted = checked.filter(F.size("quality_reasons") == 0).drop("quality_reasons")
    rejected_unique = checked.filter(F.size("quality_reasons") > 0)
    rejected_duplicates = add_quality_columns(
        _enrich_zones(_normalise_source(duplicate_raw), zones),
        source_year,
        source_month,
    ).withColumn("quality_reasons", F.array(F.lit("DUPLICATE_EXACT")))
    rejected = rejected_unique.unionByName(rejected_duplicates)

    accepted_rows = accepted.count()
    rejected_unique_rows = rejected_unique.count()
    rejected_rows = rejected.count()
    if source_rows != accepted_rows + rejected_rows:
        raise RuntimeError(
            "Row reconciliation failed: "
            f"source={source_rows}, accepted={accepted_rows}, rejected={rejected_rows}"
        )
    if rejected_rows != rejected_unique_rows + duplicate_rows:
        raise RuntimeError(
            "Reject reconciliation failed: "
            f"rejected={rejected_rows}, unique_rejects={rejected_unique_rows}, "
            f"duplicate_rows={duplicate_rows}"
        )

    source_nulls = _count_nulls(raw, source_columns)
    silver_source_columns = [SOURCE_NAMES.get(name, name) for name in source_columns]
    accepted_nulls = _count_nulls(accepted, silver_source_columns)
    null_rates_before = {
        column: source_nulls[source_name] / source_rows
        for source_name, column in zip(source_columns, silver_source_columns)
    }
    null_rates_accepted = {
        column: (accepted_nulls[column] / accepted_rows if accepted_rows else 0.0)
        for column in silver_source_columns
    }

    base_path = output_root / f"year={source_year}" / f"month={source_month:02d}"
    accepted_path = base_path / "accepted"
    rejected_path = base_path / "rejected"
    base_path.parent.mkdir(parents=True, exist_ok=True)
    staging_path = base_path.parent / f".{base_path.name}.staging-{uuid.uuid4().hex}"
    backup_path = base_path.parent / f".{base_path.name}.backup-{uuid.uuid4().hex}"
    try:
        staging_path.mkdir(parents=True, exist_ok=True)
        accepted.write.mode("overwrite").parquet(str(staging_path / "accepted"))
        rejected.write.mode("overwrite").parquet(str(staging_path / "rejected"))
    except Exception:
        if staging_path.exists():
            shutil.rmtree(staging_path)
        raise
    try:
        if base_path.exists():
            base_path.rename(backup_path)
        staging_path.rename(base_path)
    except Exception:
        if backup_path.exists() and not base_path.exists():
            backup_path.rename(base_path)
        if staging_path.exists():
            shutil.rmtree(staging_path)
        raise
    if backup_path.exists():
        shutil.rmtree(backup_path)

    reason_counts = _count_codes(rejected, "quality_reasons")
    flag_counts = _count_codes(accepted, "quality_flags")
    report: dict[str, Any] = {
        "run_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_file": source_path.name,
        "source_year": source_year,
        "source_month": source_month,
        "source_bytes": source_path.stat().st_size,
        "source_rows": source_rows,
        "distinct_source_rows": distinct_rows,
        "exact_duplicate_rows": duplicate_rows,
        "accepted_rows": accepted_rows,
        "rejected_rows": rejected_rows,
        "rejected_unique_rows": rejected_unique_rows,
        "row_reconciliation_passed": source_rows == accepted_rows + rejected_rows,
        "reject_reconciliation_passed": rejected_rows == rejected_unique_rows + duplicate_rows,
        "reject_counts_by_reason": reason_counts,
        "accepted_quality_flag_counts": flag_counts,
        "null_counts_before": source_nulls,
        "null_rates_before": null_rates_before,
        "null_counts_accepted": accepted_nulls,
        "null_rates_accepted": null_rates_accepted,
        "accepted_schema": _schema(accepted),
        "rejected_schema": _schema(rejected),
        "zone_lookup_rows": zones.count(),
        "accepted_rows_without_pickup_zone_name": accepted.filter(
            F.col("pickup_zone_name").isNull()
        ).count(),
        "accepted_rows_without_dropoff_zone_name": accepted.filter(
            F.col("dropoff_zone_name").isNull()
        ).count(),
        "accepted_output": str(accepted_path.relative_to(ROOT)).replace("\\", "/"),
        "rejected_output": str(rejected_path.relative_to(ROOT)).replace("\\", "/"),
        "accepted_output_bytes": _parquet_bytes(accepted_path),
        "rejected_output_bytes": _parquet_bytes(rejected_path),
        "elapsed_seconds": 0.0,
        "elapsed_seconds_scope": (
            "Source processing, Parquet publishing, per-month validation and metrics; "
            "excludes Spark startup/shutdown and metrics JSON serialization."
        ),
    }
    report["elapsed_seconds"] = round(time.perf_counter() - started, 3)
    metrics_suffix = (
        ""
        if output_root.resolve() == DEFAULT_OUTPUT_ROOT.resolve()
        else f"_{output_root.name}"
    )
    report_path = (
        METRICS_DIR
        / f"silver_etl_{source_year}-{source_month:02d}{metrics_suffix}.json"
    )
    _write_json(report_path, report)
    print(
        f"MONTH {source_year}-{source_month:02d} source={source_rows} "
        f"accepted={accepted_rows} rejected={rejected_rows} "
        f"duplicates={duplicate_rows} elapsed={report['elapsed_seconds']:.3f}s "
        f"metrics={report_path.relative_to(ROOT)}",
        flush=True,
    )
    return report


def run(spark: SparkSession, months: list[int], output_root: Path) -> dict[str, Any]:
    started = time.perf_counter()
    reports = [process_month(spark, 2024, month, output_root) for month in months]
    source_columns = list(SOURCE_TYPES)
    silver_columns = [SOURCE_NAMES.get(name, name) for name in source_columns]
    null_counts_before = {
        name: sum(report["null_counts_before"][name] for report in reports)
        for name in source_columns
    }
    null_counts_accepted = {
        name: sum(report["null_counts_accepted"][name] for report in reports)
        for name in silver_columns
    }
    source_rows = sum(report["source_rows"] for report in reports)
    accepted_rows = sum(report["accepted_rows"] for report in reports)
    reject_counts: dict[str, int] = {}
    flag_counts: dict[str, int] = {}
    for report in reports:
        for code, count in report["reject_counts_by_reason"].items():
            reject_counts[code] = reject_counts.get(code, 0) + count
        for code, count in report["accepted_quality_flag_counts"].items():
            flag_counts[code] = flag_counts.get(code, 0) + count
    summary = {
        "run_at_utc": datetime.now(timezone.utc).isoformat(),
        "engine": "Apache Spark local[4]",
        "source_year": 2024,
        "months": months,
        "source_rows": source_rows,
        "accepted_rows": accepted_rows,
        "rejected_rows": sum(report["rejected_rows"] for report in reports),
        "exact_duplicate_rows": sum(report["exact_duplicate_rows"] for report in reports),
        "source_bytes": sum(report["source_bytes"] for report in reports),
        "accepted_output_bytes": sum(report["accepted_output_bytes"] for report in reports),
        "rejected_output_bytes": sum(report["rejected_output_bytes"] for report in reports),
        "reject_counts_by_reason": reject_counts,
        "accepted_quality_flag_counts": flag_counts,
        "null_counts_before": null_counts_before,
        "null_rates_before": {
            name: count / source_rows for name, count in null_counts_before.items()
        },
        "null_counts_accepted": null_counts_accepted,
        "null_rates_accepted": {
            name: (count / accepted_rows if accepted_rows else 0.0)
            for name, count in null_counts_accepted.items()
        },
        "row_reconciliation_passed": all(
            report["row_reconciliation_passed"] for report in reports
        ),
        "elapsed_seconds": round(time.perf_counter() - started, 3),
        "elapsed_seconds_scope": (
            "Selected month processing and summary construction; excludes Spark "
            "startup/shutdown and final summary JSON serialization."
        ),
        "month_reports": reports,
    }
    if output_root.resolve() == DEFAULT_OUTPUT_ROOT.resolve() and months == list(range(1, 13)):
        summary_name = "phase2_silver_etl.json"
    elif len(months) == 1:
        summary_name = f"phase2_silver_etl_2024-{months[0]:02d}_{output_root.name}.json"
    else:
        summary_name = f"phase2_silver_etl_all_{output_root.name}.json"
    _write_json(METRICS_DIR / summary_name, summary)
    print(
        f"SUMMARY months={len(months)} source={summary['source_rows']} "
        f"accepted={summary['accepted_rows']} rejected={summary['rejected_rows']} "
        f"elapsed={summary['elapsed_seconds']:.3f}s",
        flush=True,
    )
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("--month", type=int, choices=range(1, 13))
    selection.add_argument("--all", action="store_true", help="Process all twelve 2024 months")
    parser.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT_ROOT)
    args = parser.parse_args()
    months = list(range(1, 13)) if args.all else [args.month]

    spark = (
        SparkSession.builder.appName("nyc-taxi-silver-etl")
        .master("local[4]")
        .config("spark.driver.memory", "4g")
        .config("spark.sql.shuffle.partitions", "8")
        .config("spark.sql.session.timeZone", "America/New_York")
        .config("spark.ui.enabled", "false")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")
    try:
        summary = run(spark, months, args.output_root.resolve())
        return 0 if summary["row_reconciliation_passed"] else 1
    finally:
        spark.stop()


if __name__ == "__main__":
    raise SystemExit(main())
