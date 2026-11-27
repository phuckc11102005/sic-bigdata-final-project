"""Tests for DuckDB Gold validation, filtering, and aggregate-only queries."""

import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

try:
    import duckdb
except ImportError:
    duckdb = None

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "dashboard"))

if duckdb is not None:
    from data import (  # noqa: E402
        DATASET_SCHEMAS,
        DashboardQueryError,
        GoldDataError,
        load_boroughs,
        load_quality_summary,
        load_time_demand,
        load_zone_demand,
        validate_gold_data,
    )


@unittest.skipIf(duckdb is None, "Dashboard data tests run in the dashboard dependency image.")
class DashboardDataTests(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.gold_root = Path(self.temp_dir.name)
        self._write_fixtures()

    def tearDown(self):
        self.temp_dir.cleanup()

    def _write_partition(self, dataset, month, rows):
        dataset_dir = self.gold_root / dataset / "year=2024" / f"month={month:02d}"
        dataset_dir.mkdir(parents=True)
        columns = DATASET_SCHEMAS[dataset]
        column_definitions = ", ".join(f'"{name}" {type_name}' for name, type_name in columns.items())
        placeholders = ", ".join("?" for _ in columns)
        output_path = dataset_dir / "part-00000.parquet"
        with duckdb.connect(database=":memory:") as connection:
            connection.execute(f"CREATE TABLE fixture ({column_definitions})")
            connection.executemany(f"INSERT INTO fixture VALUES ({placeholders})", rows)
            connection.execute(
                f"COPY fixture TO '{output_path.as_posix()}' (FORMAT PARQUET)"
            )

    def _write_fixtures(self):
        for month, rows in (
            (
                1,
                [
                    (
                        2024, 1, date(2024, 1, 2), 8, 3, 20, 40.0, 2.0,
                        100.0, 5.0, 30, 200.0, 20.0, 220.0,
                    ),
                    (
                        2024, 1, date(2024, 1, 2), 9, 3, 10, 20.0, 2.0,
                        50.0, 5.0, 15, 100.0, 10.0, 110.0,
                    ),
                ],
            ),
            (
                2,
                [
                    (
                        2024, 2, date(2024, 2, 3), 10, 7, 30, 60.0, 2.0,
                        150.0, 5.0, 45, 300.0, 30.0, 330.0,
                    )
                ],
            ),
        ):
            self._write_partition("demand_by_time", month, rows)

        zone_fields = {
            "demand_by_pickup_zone": ("pickup_zone_name", "pickup_borough"),
            "demand_by_dropoff_zone": ("dropoff_zone_name", "dropoff_borough"),
        }
        for dataset, (zone_name, borough) in zone_fields.items():
            for month, source_month, pickup_date, name, borough_value, trips in (
                (1, 1, date(2024, 1, 2), "Zone A", "Manhattan", 20),
                (2, 2, date(2024, 2, 3), "Zone B", "Queens", 30),
            ):
                row = (
                    2024,
                    source_month,
                    pickup_date,
                    8,
                    3,
                    1,
                    name,
                    borough_value,
                    trips,
                    40.0,
                    2.0,
                    100.0,
                    5.0,
                    30,
                    200.0,
                    20.0,
                    220.0,
                )
                self._write_partition(dataset, month, [row])

        quality_rows = {
            1: [
                (2024, 1, "accepted_records", "ALL_ACCEPTED", 90, 100, 0.9),
                (2024, 1, "rejected_records", "ALL_REJECTED", 10, 100, 0.1),
                (2024, 1, "rejection_reason", "R1", 8, 10, 0.8),
                (2024, 1, "rejection_reason", "R2", 5, 10, 0.5),
                (2024, 1, "accepted_anomaly_flag", "FLAG", 20, 90, 20 / 90),
                (2024, 1, "accepted_null_values", "passenger_count", 9, 90, 0.1),
                (2024, 1, "rejected_null_values", "passenger_count", 2, 10, 0.2),
            ],
            2: [
                (2024, 2, "accepted_records", "ALL_ACCEPTED", 80, 100, 0.8),
                (2024, 2, "rejected_records", "ALL_REJECTED", 20, 100, 0.2),
                (2024, 2, "rejection_reason", "R2", 20, 20, 1.0),
                (2024, 2, "accepted_anomaly_flag", "FLAG", 5, 80, 5 / 80),
                (2024, 2, "accepted_null_values", "passenger_count", 8, 80, 0.1),
                (2024, 2, "rejected_null_values", "passenger_count", 4, 20, 0.2),
            ],
        }
        for month, rows in quality_rows.items():
            self._write_partition("quality_summary", month, rows)

    def test_gold_schemas_are_validated_including_partition_columns(self):
        schemas = validate_gold_data(self.gold_root)
        self.assertEqual(set(schemas), set(DATASET_SCHEMAS))
        self.assertEqual(schemas["demand_by_time"]["pickup_date"], "DATE")
        self.assertEqual(schemas["demand_by_time"]["month"], "VARCHAR")
        self.assertEqual(schemas["demand_by_time"]["year"], "BIGINT")

    def test_time_and_zone_queries_apply_month_date_and_borough_filters(self):
        time_rows = load_time_demand(
            self.gold_root,
            (1,),
            (date(2024, 1, 1), date(2024, 1, 31)),
        )
        self.assertEqual(int(time_rows["trip_count"].sum()), 30)

        zones = load_zone_demand(
            self.gold_root,
            "demand_by_pickup_zone",
            (1, 2),
            (date(2024, 1, 1), date(2024, 12, 31)),
            "Queens",
        )
        self.assertEqual(zones["pickup_zone_name"].tolist(), ["Zone B"])
        self.assertEqual(int(zones.iloc[0]["trip_count"]), 30)
        self.assertEqual(
            load_boroughs(self.gold_root, "demand_by_dropoff_zone", (1, 2)),
            ("Manhattan", "Queens"),
        )

    def test_quality_rates_use_all_selected_month_denominators_and_preserve_overlap(self):
        quality = load_quality_summary(self.gold_root, (1, 2))
        rejected = quality[
            (quality["quality_category"] == "rejected_records")
            & (quality["quality_code"] == "ALL_REJECTED")
        ].iloc[0]
        self.assertEqual(int(rejected["record_count"]), 30)
        self.assertEqual(int(rejected["denominator_count"]), 200)

        r2 = quality[
            (quality["quality_category"] == "rejection_reason")
            & (quality["quality_code"] == "R2")
        ].iloc[0]
        self.assertEqual(int(r2["record_count"]), 25)
        self.assertEqual(int(r2["denominator_count"]), 30)
        self.assertAlmostEqual(float(r2["record_rate"]), 25 / 30)
        reasons = quality[quality["quality_category"] == "rejection_reason"]
        self.assertGreater(int(reasons["record_count"].sum()), int(rejected["record_count"]))

    def test_empty_date_range_and_invalid_month_selection_are_explicit(self):
        empty = load_time_demand(
            self.gold_root,
            (1,),
            (date(2024, 3, 1), date(2024, 3, 31)),
        )
        self.assertTrue(empty.empty)
        with self.assertRaisesRegex(DashboardQueryError, "ít nhất một tháng"):
            load_quality_summary(self.gold_root, ())
        with self.assertRaisesRegex(DashboardQueryError, "1–12"):
            load_quality_summary(self.gold_root, (13,))

    def test_missing_and_invalid_gold_data_fail_with_actionable_errors(self):
        with tempfile.TemporaryDirectory() as missing_dir:
            with self.assertRaisesRegex(GoldDataError, "Thiếu thư mục Gold"):
                validate_gold_data(Path(missing_dir))

        invalid_root = Path(self.temp_dir.name) / "invalid"
        invalid_path = invalid_root / "demand_by_time" / "year=2024" / "month=01"
        invalid_path.mkdir(parents=True)
        with duckdb.connect(database=":memory:") as connection:
            connection.execute("CREATE TABLE invalid (source_year VARCHAR)")
            connection.execute(
                f"COPY invalid TO '{(invalid_path / 'part.parquet').as_posix()}' (FORMAT PARQUET)"
            )
        with self.assertRaisesRegex(GoldDataError, "Schema Gold không khớp"):
            validate_gold_data(invalid_root)


if __name__ == "__main__":
    unittest.main()
