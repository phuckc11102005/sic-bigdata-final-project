"""DuckDB queries and Gold data-contract checks for the dashboard."""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd


DATASET_SCHEMAS: dict[str, dict[str, str]] = {
    "demand_by_time": {
        "source_year": "INTEGER",
        "source_month": "INTEGER",
        "pickup_date": "DATE",
        "pickup_hour": "INTEGER",
        "pickup_weekday": "INTEGER",
        "trip_count": "BIGINT",
        "total_trip_distance_miles": "DOUBLE",
        "avg_trip_distance_miles": "DOUBLE",
        "total_trip_duration_minutes": "DOUBLE",
        "avg_trip_duration_minutes": "DOUBLE",
        "reported_passenger_count": "BIGINT",
        "total_fare_amount": "DOUBLE",
        "total_tip_amount": "DOUBLE",
        "total_amount": "DOUBLE",
    },
    "demand_by_pickup_zone": {
        "source_year": "INTEGER",
        "source_month": "INTEGER",
        "pickup_date": "DATE",
        "pickup_hour": "INTEGER",
        "pickup_weekday": "INTEGER",
        "pickup_location_id": "INTEGER",
        "pickup_zone_name": "VARCHAR",
        "pickup_borough": "VARCHAR",
        "trip_count": "BIGINT",
        "total_trip_distance_miles": "DOUBLE",
        "avg_trip_distance_miles": "DOUBLE",
        "total_trip_duration_minutes": "DOUBLE",
        "avg_trip_duration_minutes": "DOUBLE",
        "reported_passenger_count": "BIGINT",
        "total_fare_amount": "DOUBLE",
        "total_tip_amount": "DOUBLE",
        "total_amount": "DOUBLE",
    },
    "demand_by_dropoff_zone": {
        "source_year": "INTEGER",
        "source_month": "INTEGER",
        "pickup_date": "DATE",
        "pickup_hour": "INTEGER",
        "pickup_weekday": "INTEGER",
        "dropoff_location_id": "INTEGER",
        "dropoff_zone_name": "VARCHAR",
        "dropoff_borough": "VARCHAR",
        "trip_count": "BIGINT",
        "total_trip_distance_miles": "DOUBLE",
        "avg_trip_distance_miles": "DOUBLE",
        "total_trip_duration_minutes": "DOUBLE",
        "avg_trip_duration_minutes": "DOUBLE",
        "reported_passenger_count": "BIGINT",
        "total_fare_amount": "DOUBLE",
        "total_tip_amount": "DOUBLE",
        "total_amount": "DOUBLE",
    },
    "quality_summary": {
        "source_year": "INTEGER",
        "source_month": "INTEGER",
        "quality_category": "VARCHAR",
        "quality_code": "VARCHAR",
        "record_count": "BIGINT",
        "denominator_count": "BIGINT",
        "record_rate": "DOUBLE",
    },
}

PARTITION_SCHEMA = {"year": {"BIGINT", "INTEGER"}, "month": {"BIGINT", "INTEGER", "VARCHAR"}}
DATASET_NAMES = tuple(DATASET_SCHEMAS)


class GoldDataError(RuntimeError):
    """Raised when Gold files are missing, invalid, or cannot be queried."""


class DashboardQueryError(ValueError):
    """Raised when a dashboard query receives an invalid selection."""


def _parquet_files(gold_root: Path, dataset: str) -> list[str]:
    if dataset not in DATASET_SCHEMAS:
        raise DashboardQueryError(f"Dataset Gold không được hỗ trợ: {dataset}")
    dataset_path = gold_root / dataset
    if not dataset_path.is_dir():
        raise GoldDataError(f"Thiếu thư mục Gold `{dataset_path}`.")
    files = sorted(str(path) for path in dataset_path.rglob("*.parquet") if path.is_file())
    if not files:
        raise GoldDataError(f"Không tìm thấy file Parquet trong `{dataset_path}`.")
    return files


def _month_filter(months: tuple[int, ...]) -> tuple[str, list[int]]:
    if not months:
        raise DashboardQueryError("Vui lòng chọn ít nhất một tháng để xem dữ liệu.")
    if any(not isinstance(month, int) or month < 1 or month > 12 for month in months):
        raise DashboardQueryError("Tháng phải nằm trong phạm vi 1–12.")
    return ", ".join("?" for _ in months), list(months)


def _run_frame(
    gold_root: Path,
    dataset: str,
    query: str,
    parameters: list[Any],
) -> pd.DataFrame:
    files = _parquet_files(gold_root, dataset)
    try:
        with duckdb.connect(database=":memory:") as connection:
            return connection.execute(query, [files, *parameters]).fetchdf()
    except duckdb.Error as exc:
        raise GoldDataError(
            f"DuckDB không thể truy vấn Gold `{dataset}`. "
            "Kiểm tra Parquet và quyền đọc thư mục data/gold."
        ) from exc


def validate_gold_data(gold_root: Path) -> dict[str, dict[str, str]]:
    """Check all four Gold folders and their observed Parquet schemas."""
    schemas: dict[str, dict[str, str]] = {}
    try:
        with duckdb.connect(database=":memory:") as connection:
            for dataset, expected in DATASET_SCHEMAS.items():
                files = _parquet_files(gold_root, dataset)
                described = connection.execute(
                    "DESCRIBE SELECT * FROM read_parquet(?, hive_partitioning = true)",
                    [files],
                ).fetchall()
                actual = {str(row[0]): str(row[1]).upper() for row in described}
                missing_partition = sorted(set(PARTITION_SCHEMA) - set(actual))
                allowed = set(expected) | set(PARTITION_SCHEMA)
                missing = sorted(set(expected) - set(actual))
                unexpected = sorted(set(actual) - allowed)
                wrong_types = {
                    name: {
                        "expected": expected_types,
                        "actual": actual[name],
                    }
                    for name, expected_types in {
                        **{name: {kind} for name, kind in expected.items()},
                        **PARTITION_SCHEMA,
                    }.items()
                    if name in actual and actual[name] not in expected_types
                }
                if missing or missing_partition or unexpected or wrong_types:
                    raise GoldDataError(
                        f"Schema Gold không khớp ở `{dataset}`: "
                        f"thiếu={missing}, thiếu partition={missing_partition}, "
                        f"thừa={unexpected}, sai kiểu={wrong_types}."
                    )
                schemas[dataset] = actual
    except duckdb.Error as exc:
        raise GoldDataError(
            "DuckDB không đọc được schema Gold. Kiểm tra Parquet, partition và quyền truy cập."
        ) from exc
    return schemas


def load_time_demand(
    gold_root: Path,
    months: tuple[int, ...],
    date_range: tuple[date, date],
) -> pd.DataFrame:
    month_sql, month_values = _month_filter(months)
    return _run_frame(
        gold_root,
        "demand_by_time",
        f"""
            SELECT source_month, pickup_date, pickup_hour, pickup_weekday,
                   trip_count, total_trip_distance_miles, avg_trip_distance_miles,
                   avg_trip_duration_minutes
            FROM read_parquet(?, hive_partitioning = true)
            WHERE source_year = 2024
              AND source_month IN ({month_sql})
              AND pickup_date BETWEEN ? AND ?
            ORDER BY pickup_date, pickup_hour
        """,
        [*month_values, date_range[0], date_range[1]],
    )


def load_zone_demand(
    gold_root: Path,
    dataset: str,
    months: tuple[int, ...],
    date_range: tuple[date, date],
    borough: str | None,
    limit: int = 20,
) -> pd.DataFrame:
    zone_fields = {
        "demand_by_pickup_zone": ("pickup_location_id", "pickup_zone_name", "pickup_borough"),
        "demand_by_dropoff_zone": ("dropoff_location_id", "dropoff_zone_name", "dropoff_borough"),
    }
    if dataset not in zone_fields:
        raise DashboardQueryError(f"Dataset khu vực không được hỗ trợ: {dataset}")
    if limit < 1 or limit > 100:
        raise DashboardQueryError("Số khu vực cần hiển thị phải nằm trong khoảng 1–100.")
    month_sql, month_values = _month_filter(months)
    zone_id, zone_name, borough_column = zone_fields[dataset]
    borough_sql = f"AND {borough_column} = ?" if borough else ""
    parameters: list[Any] = [
        *month_values,
        date_range[0],
        date_range[1],
    ]
    if borough:
        parameters.append(borough)
    parameters.append(limit)
    return _run_frame(
        gold_root,
        dataset,
        f"""
            SELECT {zone_id}, {zone_name}, {borough_column},
                   SUM(trip_count)::BIGINT AS trip_count
            FROM read_parquet(?, hive_partitioning = true)
            WHERE source_year = 2024
              AND source_month IN ({month_sql})
              AND pickup_date BETWEEN ? AND ?
              {borough_sql}
            GROUP BY {zone_id}, {zone_name}, {borough_column}
            ORDER BY trip_count DESC, {zone_name}
            LIMIT ?
        """,
        parameters,
    )


def load_boroughs(
    gold_root: Path,
    dataset: str,
    months: tuple[int, ...],
) -> tuple[str, ...]:
    borough_column = {
        "demand_by_pickup_zone": "pickup_borough",
        "demand_by_dropoff_zone": "dropoff_borough",
    }.get(dataset)
    if borough_column is None:
        raise DashboardQueryError(f"Dataset khu vực không được hỗ trợ: {dataset}")
    month_sql, month_values = _month_filter(months)
    result = _run_frame(
        gold_root,
        dataset,
        f"""
            SELECT DISTINCT {borough_column} AS borough
            FROM read_parquet(?, hive_partitioning = true)
            WHERE source_year = 2024
              AND source_month IN ({month_sql})
              AND {borough_column} IS NOT NULL
            ORDER BY borough
        """,
        month_values,
    )
    return tuple(str(value) for value in result["borough"].tolist())


def load_quality_summary(
    gold_root: Path,
    months: tuple[int, ...],
) -> pd.DataFrame:
    month_sql, month_values = _month_filter(months)
    return _run_frame(
        gold_root,
        "quality_summary",
        f"""
            WITH filtered AS (
                SELECT source_year, source_month, quality_category, quality_code, record_count
                FROM read_parquet(?, hive_partitioning = true)
                WHERE source_year = 2024 AND source_month IN ({month_sql})
            ),
            monthly_totals AS (
                SELECT source_year, source_month,
                       MAX(record_count) FILTER (
                           WHERE quality_category = 'accepted_records'
                       ) AS accepted_count,
                       MAX(record_count) FILTER (
                           WHERE quality_category = 'rejected_records'
                       ) AS rejected_count
                FROM filtered
                GROUP BY source_year, source_month
            ),
            monthly_denominators AS (
                SELECT source_year, source_month,
                       'total_records' AS denominator_category,
                       accepted_count + rejected_count AS denominator_count
                FROM monthly_totals
                UNION ALL
                SELECT source_year, source_month,
                       'rejected_population' AS denominator_category,
                       rejected_count AS denominator_count
                FROM monthly_totals
                UNION ALL
                SELECT source_year, source_month,
                       'accepted_population' AS denominator_category,
                       accepted_count AS denominator_count
                FROM monthly_totals
            ),
            category_denominators AS (
                SELECT denominator_category, SUM(denominator_count) AS denominator_count
                FROM monthly_denominators
                GROUP BY denominator_category
            ),
            grouped AS (
                SELECT quality_category, quality_code, SUM(record_count) AS record_count
                FROM filtered
                GROUP BY quality_category, quality_code
            )
            SELECT grouped.quality_category, grouped.quality_code,
                   grouped.record_count,
                   category_denominators.denominator_count,
                   grouped.record_count / NULLIF(category_denominators.denominator_count, 0)
                       AS record_rate
            FROM grouped
            JOIN category_denominators
              ON category_denominators.denominator_category = CASE
                        WHEN grouped.quality_category IN (
                            'accepted_records', 'rejected_records'
                        ) THEN 'total_records'
                        WHEN grouped.quality_category IN (
                            'rejection_reason', 'rejected_null_values'
                        ) THEN 'rejected_population'
                        ELSE 'accepted_population'
                 END
            ORDER BY grouped.quality_category, grouped.record_count DESC, grouped.quality_code
        """,
        month_values,
    )
