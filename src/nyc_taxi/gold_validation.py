"""Reread Gold Parquet and reconcile it with Silver aggregate counts."""

from __future__ import annotations

import argparse
import json
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pyspark.sql import SparkSession, functions as F

from nyc_taxi.gold_etl import (
    DEFAULT_GOLD_ROOT,
    DEFAULT_SILVER_ROOT,
    METRICS_DIR,
    OPTIONAL_NULL_COLUMNS,
)


ROOT = Path(__file__).resolve().parents[2]
GOLD_NAMES = ["demand_by_time", "demand_by_pickup_zone", "demand_by_dropoff_zone", "quality_summary"]
TIME_FIELDS = [
    ("source_year", "int"),
    ("source_month", "int"),
    ("pickup_date", "date"),
    ("pickup_hour", "int"),
    ("pickup_weekday", "int"),
]
METRIC_FIELDS = [
    ("trip_count", "bigint"),
    ("total_trip_distance_miles", "double"),
    ("avg_trip_distance_miles", "double"),
    ("total_trip_duration_minutes", "double"),
    ("avg_trip_duration_minutes", "double"),
    ("reported_passenger_count", "bigint"),
    ("total_fare_amount", "double"),
    ("total_tip_amount", "double"),
    ("total_amount", "double"),
]
EXPECTED_DEMAND_SCHEMAS = {
    "demand_by_time": TIME_FIELDS + METRIC_FIELDS,
    "demand_by_pickup_zone": TIME_FIELDS
    + [
        ("pickup_location_id", "int"),
        ("pickup_zone_name", "string"),
        ("pickup_borough", "string"),
    ]
    + METRIC_FIELDS,
    "demand_by_dropoff_zone": TIME_FIELDS
    + [
        ("dropoff_location_id", "int"),
        ("dropoff_zone_name", "string"),
        ("dropoff_borough", "string"),
    ]
    + METRIC_FIELDS,
}
EXPECTED_QUALITY_SCHEMA = [
    ("source_year", "int"),
    ("source_month", "int"),
    ("quality_category", "string"),
    ("quality_code", "string"),
    ("record_count", "bigint"),
    ("denominator_count", "bigint"),
    ("record_rate", "double"),
]


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def _count_codes(frame, column: str) -> dict[str, int]:
    return {
        row["code"]: int(row["count"])
        for row in frame.select(F.explode(column).alias("code")).groupBy("code").count().collect()
    }


def _count_nulls(frame) -> dict[str, int]:
    result = frame.agg(
        *[
            F.sum(F.col(column).isNull().cast("long")).alias(column)
            for column in OPTIONAL_NULL_COLUMNS
        ]
    ).first()
    return {column: int(result[column] or 0) for column in OPTIONAL_NULL_COLUMNS}


def _schema(frame) -> list[tuple[str, str]]:
    return [(field.name, field.dataType.simpleString()) for field in frame.schema.fields]


def validate(spark: SparkSession, months: list[int], silver_root: Path, gold_root: Path) -> dict[str, Any]:
    started = time.perf_counter()
    report_months: list[dict[str, Any]] = []
    for month in months:
        silver_base = silver_root / "year=2024" / f"month={month:02d}"
        accepted = spark.read.parquet(str(silver_base / "accepted"))
        rejected = spark.read.parquet(str(silver_base / "rejected"))
        gold = {name: spark.read.parquet(str(gold_root / name / "year=2024" / f"month={month:02d}")) for name in GOLD_NAMES}
        accepted_rows, rejected_rows = accepted.count(), rejected.count()
        demand_totals = {name: int(gold[name].agg(F.sum("trip_count").alias("total")).first()["total"] or 0)
                         for name in GOLD_NAMES[:3]}
        quality = {
            (row["quality_category"], row["quality_code"]): {
                "record_count": int(row["record_count"]),
                "denominator_count": int(row["denominator_count"]),
                "record_rate": row["record_rate"],
            }
            for row in gold["quality_summary"].collect()
        }
        expected_reasons, expected_flags = _count_codes(rejected, "quality_reasons"), _count_codes(accepted, "quality_flags")
        observed_reasons = {
            code: values["record_count"]
            for (category, code), values in quality.items()
            if category == "rejection_reason"
        }
        observed_flags = {
            code: values["record_count"]
            for (category, code), values in quality.items()
            if category == "accepted_anomaly_flag"
        }
        accepted_nulls, rejected_nulls = _count_nulls(accepted), _count_nulls(rejected)
        quality_nulls_reconcile = all(
            quality.get((category, column), {}).get("record_count") == null_count
            and quality.get((category, column), {}).get("denominator_count") == denominator
            and quality.get((category, column), {}).get("record_rate")
            == (null_count / denominator if denominator else None)
            for category, values, denominator in (
                ("accepted_null_values", accepted_nulls, accepted_rows),
                ("rejected_null_values", rejected_nulls, rejected_rows),
            )
            for column, null_count in values.items()
        )
        quality_totals_reconcile = (
            quality.get(("accepted_records", "ALL_ACCEPTED"), {}).get("record_count") == accepted_rows
            and quality.get(("accepted_records", "ALL_ACCEPTED"), {}).get("denominator_count")
            == accepted_rows + rejected_rows
            and quality.get(("rejected_records", "ALL_REJECTED"), {}).get("record_count") == rejected_rows
            and quality.get(("rejected_records", "ALL_REJECTED"), {}).get("denominator_count")
            == accepted_rows + rejected_rows
        )
        quality_rates_reconcile = all(
            values["record_rate"] is None
            if values["denominator_count"] == 0
            else abs(values["record_rate"] - values["record_count"] / values["denominator_count"]) < 1e-12
            for values in quality.values()
        )
        checks = {
            "demand_by_time_reconciles": demand_totals["demand_by_time"] == accepted_rows,
            "demand_by_pickup_zone_reconciles": demand_totals["demand_by_pickup_zone"] == accepted_rows,
            "demand_by_dropoff_zone_reconciles": demand_totals["demand_by_dropoff_zone"] == accepted_rows,
            "quality_totals_reconcile": quality_totals_reconcile,
            "quality_rates_reconcile": quality_rates_reconcile,
            "rejection_reason_counts_reconcile": observed_reasons == expected_reasons,
            "accepted_flag_counts_reconcile": observed_flags == expected_flags,
            "accepted_and_rejected_null_counts_reconcile": quality_nulls_reconcile,
            "demand_schemas_match_contract": all(
                _schema(gold[name]) == expected for name, expected in EXPECTED_DEMAND_SCHEMAS.items()
            ),
            "quality_schema_matches_contract": _schema(gold["quality_summary"]) == EXPECTED_QUALITY_SCHEMA,
        }
        report_months.append({"month": month, "accepted_rows": accepted_rows, "rejected_rows": rejected_rows,
                              "gold_rows": {name: gold[name].count() for name in GOLD_NAMES},
                              "demand_trip_totals": demand_totals, "checks": checks, "passed": all(checks.values())})
    report = {"validated_at_utc": datetime.now(timezone.utc).isoformat(), "engine": "Apache Spark local[4]", "source": "Silver and Gold Parquet reread",
              "months": report_months, "passed": all(item["passed"] for item in report_months),
              "elapsed_seconds": round(time.perf_counter() - started, 3)}
    suffix = "phase3_gold_validation.json" if months == list(range(1, 13)) and gold_root.resolve() == DEFAULT_GOLD_ROOT.resolve() else f"phase3_gold_validation_{len(months)}months_{gold_root.name}.json"
    _write_json(METRICS_DIR / suffix, report)
    print(f"VALIDATION months={len(months)} passed={report['passed']} elapsed={report['elapsed_seconds']:.3f}s", flush=True)
    if not report["passed"]:
        raise RuntimeError("Gold validation failed; see metrics report")
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("--month", type=int, choices=range(1, 13))
    selection.add_argument("--all", action="store_true")
    parser.add_argument("--silver-root", type=Path, default=DEFAULT_SILVER_ROOT)
    parser.add_argument("--gold-root", type=Path, default=DEFAULT_GOLD_ROOT)
    args = parser.parse_args()
    months = list(range(1, 13)) if args.all else [args.month]
    spark = (SparkSession.builder.appName("nyc-taxi-gold-validation").master("local[4]")
             .config("spark.driver.memory", "4g").config("spark.sql.shuffle.partitions", "8")
             .config("spark.sql.session.timeZone", "America/New_York").config("spark.ui.enabled", "false").getOrCreate())
    spark.sparkContext.setLogLevel("WARN")
    try:
        validate(spark, months, args.silver_root.resolve(), args.gold_root.resolve())
        return 0
    finally:
        spark.stop()


if __name__ == "__main__":
    raise SystemExit(main())
