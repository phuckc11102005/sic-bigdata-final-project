"""Gold analytics built exclusively from validated Silver NYC Taxi outputs."""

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


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_SILVER_ROOT = ROOT / "data" / "silver"
DEFAULT_GOLD_ROOT = ROOT / "data" / "gold"
METRICS_DIR = ROOT / "results" / "metrics"
TIME_KEYS = ["source_year", "source_month", "pickup_date", "pickup_hour", "pickup_weekday"]
PICKUP_ZONE_KEYS = TIME_KEYS + ["pickup_location_id", "pickup_zone_name", "pickup_borough"]
DROPOFF_ZONE_KEYS = TIME_KEYS + ["dropoff_location_id", "dropoff_zone_name", "dropoff_borough"]
OPTIONAL_NULL_COLUMNS = [
    "passenger_count",
    "ratecode_id",
    "store_and_fwd_flag",
    "congestion_surcharge",
    "airport_fee",
]


def _require_columns(frame: DataFrame, columns: list[str], label: str) -> None:
    missing = sorted(set(columns) - set(frame.columns))
    if missing:
        raise ValueError(f"{label} is missing required Silver columns: {missing}")


def _demand_metrics(frame: DataFrame, keys: list[str]) -> DataFrame:
    """Return one row per requested demand grain; NULL optional measures stay NULL."""
    _require_columns(
        frame,
        keys + ["trip_distance", "trip_duration_minutes", "passenger_count", "fare_amount", "tip_amount", "total_amount"],
        "Accepted Silver input",
    )
    return frame.groupBy(*keys).agg(
        F.count(F.lit(1)).cast("long").alias("trip_count"),
        F.sum("trip_distance").cast("double").alias("total_trip_distance_miles"),
        F.avg("trip_distance").cast("double").alias("avg_trip_distance_miles"),
        F.sum("trip_duration_minutes").cast("double").alias("total_trip_duration_minutes"),
        F.avg("trip_duration_minutes").cast("double").alias("avg_trip_duration_minutes"),
        F.sum("passenger_count").cast("long").alias("reported_passenger_count"),
        F.sum("fare_amount").cast("double").alias("total_fare_amount"),
        F.sum("tip_amount").cast("double").alias("total_tip_amount"),
        F.sum("total_amount").cast("double").alias("total_amount"),
    )


def build_gold_datasets(accepted: DataFrame, rejected: DataFrame) -> dict[str, DataFrame]:
    """Build demand and data-quality aggregates without collecting trip rows."""
    _require_columns(accepted, TIME_KEYS + ["quality_flags"], "Accepted Silver input")
    _require_columns(
        accepted,
        OPTIONAL_NULL_COLUMNS,
        "Accepted Silver input",
    )
    _require_columns(
        rejected,
        ["source_year", "source_month", "quality_reasons"] + OPTIONAL_NULL_COLUMNS,
        "Rejected Silver input",
    )

    accepted_counts = accepted.groupBy("source_year", "source_month").agg(
        F.count(F.lit(1)).cast("long").alias("record_count")
    )
    rejected_counts = rejected.groupBy("source_year", "source_month").agg(
        F.count(F.lit(1)).cast("long").alias("record_count")
    )
    source_counts = accepted_counts.select(
        "source_year",
        "source_month",
        F.col("record_count").alias("accepted_rows"),
    ).join(
        rejected_counts.select(
            "source_year",
            "source_month",
            F.col("record_count").alias("rejected_rows"),
        ),
        ["source_year", "source_month"],
    ).withColumn(
        "source_rows", F.col("accepted_rows") + F.col("rejected_rows")
    )

    def quality_rows(counts: DataFrame, denominators: DataFrame, category: str) -> DataFrame:
        return (
            counts.join(denominators, ["source_year", "source_month"])
            .withColumn("quality_category", F.lit(category))
            .withColumn(
                "record_rate",
                F.when(
                    F.col("denominator_count") > 0,
                    F.col("record_count") / F.col("denominator_count"),
                ).otherwise(F.lit(None).cast("double")),
            )
            .select(
                "source_year",
                "source_month",
                "quality_category",
                "quality_code",
                "record_count",
                "denominator_count",
                "record_rate",
            )
        )

    source_denominator = source_counts.select(
        "source_year", "source_month", F.col("source_rows").alias("denominator_count")
    )
    accepted_denominator = accepted_counts.select(
        "source_year", "source_month", F.col("record_count").alias("denominator_count")
    )
    rejected_denominator = rejected_counts.select(
        "source_year", "source_month", F.col("record_count").alias("denominator_count")
    )

    def total_count(counts: DataFrame, code: str, denominator: DataFrame, category: str) -> DataFrame:
        return quality_rows(
            counts.withColumn("quality_code", F.lit(code)),
            denominator,
            category,
        )

    def exploded_counts(frame: DataFrame, array_column: str) -> DataFrame:
        return (
            frame.select(
                "source_year",
                "source_month",
                F.explode(array_column).alias("quality_code"),
            )
            .groupBy("source_year", "source_month", "quality_code")
            .agg(F.count(F.lit(1)).cast("long").alias("record_count"))
        )

    def null_counts(frame: DataFrame, category: str) -> DataFrame:
        denominators = frame.groupBy("source_year", "source_month").agg(
            F.count(F.lit(1)).cast("long").alias("denominator_count")
        )
        counts = frame.groupBy("source_year", "source_month").agg(
            *[
                F.sum(F.col(column).isNull().cast("long")).alias(column)
                for column in OPTIONAL_NULL_COLUMNS
            ]
        )
        rows = [
            counts.select(
                "source_year",
                "source_month",
                F.lit(column).alias("quality_code"),
                F.col(column).cast("long").alias("record_count"),
            )
            for column in OPTIONAL_NULL_COLUMNS
        ]
        combined = rows[0]
        for row in rows[1:]:
            combined = combined.unionByName(row)
        return quality_rows(
            combined,
            denominators,
            category,
        )

    quality = (
        total_count(accepted_counts, "ALL_ACCEPTED", source_denominator, "accepted_records")
        .unionByName(total_count(rejected_counts, "ALL_REJECTED", source_denominator, "rejected_records"))
        .unionByName(quality_rows(
            exploded_counts(rejected, "quality_reasons"),
            rejected_denominator,
            "rejection_reason",
        ))
        .unionByName(quality_rows(
            exploded_counts(accepted, "quality_flags"),
            accepted_denominator,
            "accepted_anomaly_flag",
        ))
        .unionByName(null_counts(accepted, "accepted_null_values"))
        .unionByName(null_counts(rejected, "rejected_null_values"))
    )
    return {
        "demand_by_time": _demand_metrics(accepted, TIME_KEYS),
        "demand_by_pickup_zone": _demand_metrics(accepted, PICKUP_ZONE_KEYS),
        "demand_by_dropoff_zone": _demand_metrics(accepted, DROPOFF_ZONE_KEYS),
        "quality_summary": quality,
    }


def _parquet_bytes(path: Path) -> int:
    return sum(file.stat().st_size for file in path.rglob("*.parquet"))


def _schema(frame: DataFrame) -> list[dict[str, str]]:
    return [{"name": field.name, "type": field.dataType.simpleString()} for field in frame.schema.fields]


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _publish_month(datasets: dict[str, DataFrame], gold_root: Path, year: int, month: int) -> dict[str, Path]:
    staging_root = gold_root / f".staging-{year}-{month:02d}-{uuid.uuid4().hex}"
    backup_root = gold_root / f".backup-{year}-{month:02d}-{uuid.uuid4().hex}"
    published: dict[str, Path] = {}
    backed_up: set[str] = set()
    try:
        for name, frame in datasets.items():
            staging_target = staging_root / name / f"year={year}" / f"month={month:02d}"
            frame.write.mode("overwrite").parquet(str(staging_target))
        for name in datasets:
            target = gold_root / name / f"year={year}" / f"month={month:02d}"
            backup = backup_root / name / f"year={year}" / f"month={month:02d}"
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists():
                backup.parent.mkdir(parents=True, exist_ok=True)
                target.rename(backup)
                backed_up.add(name)
            (staging_root / name / f"year={year}" / f"month={month:02d}").rename(target)
            published[name] = target
    except Exception as publish_error:
        rollback_errors = []
        for name in reversed(list(datasets)):
            target = gold_root / name / f"year={year}" / f"month={month:02d}"
            backup = backup_root / name / f"year={year}" / f"month={month:02d}"
            try:
                if name in published and target.exists():
                    shutil.rmtree(target)
                if name in backed_up and backup.exists():
                    backup.rename(target)
            except OSError as rollback_error:
                rollback_errors.append(f"{name}: {rollback_error}")
        if rollback_errors:
            raise RuntimeError(
                f"Gold publish failed ({publish_error}); rollback was incomplete: "
                + "; ".join(rollback_errors)
            ) from publish_error
        raise
    finally:
        if staging_root.exists():
            shutil.rmtree(staging_root)
        if backup_root.exists() and not backed_up.intersection(
            name for name in datasets
            if (backup_root / name / f"year={year}" / f"month={month:02d}").exists()
        ):
            shutil.rmtree(backup_root)
    if backup_root.exists():
        shutil.rmtree(backup_root)
    return published


def process_month(spark: SparkSession, month: int, silver_root: Path, gold_root: Path) -> dict[str, Any]:
    started = time.perf_counter()
    year = 2024
    silver_base = silver_root / f"year={year}" / f"month={month:02d}"
    accepted_path, rejected_path = silver_base / "accepted", silver_base / "rejected"
    if not accepted_path.is_dir() or not rejected_path.is_dir():
        raise FileNotFoundError(f"Silver accepted/rejected partitions are required: {silver_base}")
    accepted, rejected = spark.read.parquet(str(accepted_path)), spark.read.parquet(str(rejected_path))
    datasets = build_gold_datasets(accepted, rejected)
    input_counts = {"accepted_rows": accepted.count(), "rejected_rows": rejected.count()}
    output_counts = {name: frame.count() for name, frame in datasets.items()}
    paths = _publish_month(datasets, gold_root, year, month)
    report = {
        "run_at_utc": datetime.now(timezone.utc).isoformat(), "engine": "Apache Spark local[4]",
        "source": "Silver accepted/rejected Parquet only", "source_year": year, "source_month": month,
        **input_counts, "source_rows": input_counts["accepted_rows"] + input_counts["rejected_rows"],
        "outputs": {
            name: {"rows": output_counts[name], "bytes": _parquet_bytes(path), "schema": _schema(datasets[name]),
                   "path": str(path.relative_to(ROOT)).replace("\\", "/")}
            for name, path in paths.items()
        },
        "elapsed_seconds": round(time.perf_counter() - started, 3),
        "elapsed_seconds_scope": "Silver read, Gold aggregation, Parquet publish, and aggregate counts; excludes Spark startup/shutdown.",
    }
    _write_json(METRICS_DIR / f"gold_etl_{year}-{month:02d}.json", report)
    print(f"MONTH {year}-{month:02d} accepted={input_counts['accepted_rows']} rejected={input_counts['rejected_rows']} elapsed={report['elapsed_seconds']:.3f}s", flush=True)
    return report


def run(spark: SparkSession, months: list[int], silver_root: Path, gold_root: Path) -> dict[str, Any]:
    started = time.perf_counter()
    reports = [process_month(spark, month, silver_root, gold_root) for month in months]
    summary = {
        "run_at_utc": datetime.now(timezone.utc).isoformat(), "engine": "Apache Spark local[4]",
        "source": "Silver accepted/rejected Parquet only", "source_year": 2024, "months": months,
        "accepted_rows": sum(item["accepted_rows"] for item in reports),
        "rejected_rows": sum(item["rejected_rows"] for item in reports),
        "source_rows": sum(item["source_rows"] for item in reports),
        "output_rows": {name: sum(item["outputs"][name]["rows"] for item in reports) for name in reports[0]["outputs"]},
        "output_bytes": {name: sum(item["outputs"][name]["bytes"] for item in reports) for name in reports[0]["outputs"]},
        "elapsed_seconds": round(time.perf_counter() - started, 3), "month_reports": reports,
    }
    suffix = "phase3_gold_etl.json" if months == list(range(1, 13)) and gold_root.resolve() == DEFAULT_GOLD_ROOT.resolve() else f"phase3_gold_etl_{len(months)}months_{gold_root.name}.json"
    _write_json(METRICS_DIR / suffix, summary)
    print(f"SUMMARY months={len(months)} accepted={summary['accepted_rows']} rejected={summary['rejected_rows']} elapsed={summary['elapsed_seconds']:.3f}s", flush=True)
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("--month", type=int, choices=range(1, 13))
    selection.add_argument("--all", action="store_true")
    parser.add_argument("--silver-root", type=Path, default=DEFAULT_SILVER_ROOT)
    parser.add_argument("--gold-root", type=Path, default=DEFAULT_GOLD_ROOT)
    args = parser.parse_args()
    months = list(range(1, 13)) if args.all else [args.month]
    spark = (SparkSession.builder.appName("nyc-taxi-gold-etl").master("local[4]")
             .config("spark.driver.memory", "4g").config("spark.sql.shuffle.partitions", "8")
             .config("spark.sql.session.timeZone", "America/New_York").config("spark.ui.enabled", "false").getOrCreate())
    spark.sparkContext.setLogLevel("WARN")
    try:
        run(spark, months, args.silver_root.resolve(), args.gold_root.resolve())
        return 0
    finally:
        spark.stop()


if __name__ == "__main__":
    raise SystemExit(main())
