"""Unit tests for Gold demand and quality aggregations."""

import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from pyspark.sql import SparkSession
from pyspark.sql.types import (
    ArrayType, DateType, DoubleType, IntegerType, LongType, StringType, StructField, StructType,
)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from nyc_taxi.gold_etl import _publish_month, build_gold_datasets


class GoldAggregationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spark = (SparkSession.builder.appName("gold-aggregation-unit-tests").master("local[2]")
                     .config("spark.ui.enabled", "false").config("spark.sql.shuffle.partitions", "2").getOrCreate())
        cls.spark.sparkContext.setLogLevel("ERROR")

    @classmethod
    def tearDownClass(cls):
        cls.spark.stop()

    def test_demand_grains_and_quality_counts(self):
        accepted_schema = StructType([
            StructField("source_year", IntegerType(), False), StructField("source_month", IntegerType(), False),
            StructField("pickup_date", DateType(), False), StructField("pickup_hour", IntegerType(), False),
            StructField("pickup_weekday", IntegerType(), False), StructField("pickup_location_id", IntegerType(), False),
            StructField("pickup_zone_name", StringType(), False), StructField("pickup_borough", StringType(), False),
            StructField("dropoff_location_id", IntegerType(), False), StructField("dropoff_zone_name", StringType(), False),
            StructField("dropoff_borough", StringType(), False), StructField("trip_distance", DoubleType(), False),
            StructField("trip_duration_minutes", DoubleType(), False), StructField("passenger_count", IntegerType(), True),
            StructField("ratecode_id", IntegerType(), True), StructField("store_and_fwd_flag", StringType(), True),
            StructField("congestion_surcharge", DoubleType(), True), StructField("airport_fee", DoubleType(), True),
            StructField("fare_amount", DoubleType(), False), StructField("tip_amount", DoubleType(), False),
            StructField("total_amount", DoubleType(), False), StructField("quality_flags", ArrayType(StringType()), False),
        ])
        accepted = self.spark.createDataFrame([
            (2024, 1, date(2024, 1, 2), 8, 3, 1, "A", "Manhattan", 2, "B", "Queens", 2.0, 10.0, 1, 1, "N", 2.0, 0.0, 10.0, 2.0, 12.0, []),
            (2024, 1, date(2024, 1, 2), 8, 3, 1, "A", "Manhattan", 3, "C", "Queens", 4.0, 20.0, None, None, None, None, None, 20.0, 3.0, 23.0, ["ZERO_TRIP_DISTANCE"]),
        ], accepted_schema)
        rejected = self.spark.createDataFrame(
            [
                (2024, 1, ["NONPOSITIVE_TRIP_DURATION"], None, None, None, None, None),
                (2024, 1, ["NONPOSITIVE_TRIP_DURATION", "UNKNOWN_PICKUP_ZONE_ID"], 1, 1, "N", 2.0, 0.0),
            ],
            StructType([
                StructField("source_year", IntegerType(), False),
                StructField("source_month", IntegerType(), False),
                StructField("quality_reasons", ArrayType(StringType()), False),
                StructField("passenger_count", IntegerType(), True),
                StructField("ratecode_id", IntegerType(), True),
                StructField("store_and_fwd_flag", StringType(), True),
                StructField("congestion_surcharge", DoubleType(), True),
                StructField("airport_fee", DoubleType(), True),
            ]),
        )
        datasets = build_gold_datasets(accepted, rejected)
        time_row = datasets["demand_by_time"].first()
        self.assertEqual(time_row["trip_count"], 2)
        self.assertEqual(time_row["total_trip_distance_miles"], 6.0)
        self.assertEqual(time_row["reported_passenger_count"], 1)
        self.assertEqual(datasets["demand_by_pickup_zone"].count(), 1)
        self.assertEqual(datasets["demand_by_dropoff_zone"].count(), 2)
        quality = {(row["quality_category"], row["quality_code"]): row["record_count"] for row in datasets["quality_summary"].collect()}
        self.assertEqual(quality[("accepted_records", "ALL_ACCEPTED")], 2)
        self.assertEqual(quality[("rejected_records", "ALL_REJECTED")], 2)
        self.assertEqual(quality[("rejection_reason", "NONPOSITIVE_TRIP_DURATION")], 2)
        self.assertEqual(quality[("accepted_anomaly_flag", "ZERO_TRIP_DISTANCE")], 1)
        quality_rows = {
            (row["quality_category"], row["quality_code"]): row
            for row in datasets["quality_summary"].collect()
        }
        accepted_null = quality_rows[("accepted_null_values", "passenger_count")]
        self.assertEqual(accepted_null["record_count"], 1)
        self.assertEqual(accepted_null["denominator_count"], 2)
        self.assertEqual(accepted_null["record_rate"], 0.5)
        rejected_null = quality_rows[("rejected_null_values", "passenger_count")]
        self.assertEqual(rejected_null["record_count"], 1)
        self.assertEqual(rejected_null["denominator_count"], 2)
        self.assertEqual(rejected_null["record_rate"], 0.5)

    def test_failed_publish_preserves_all_existing_month_outputs(self):
        datasets = {
            name: self.spark.createDataFrame([(1,)], ["value"])
            for name in ("first", "second", "third", "fourth")
        }
        changed = {
            name: self.spark.createDataFrame([(2,)], ["value"])
            for name in datasets
        }
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            _publish_month(datasets, root, 2024, 1)
            original_rename = Path.rename

            def fail_on_fourth_staged_output(path, target):
                if any(part.startswith(".staging-") for part in path.parts) and "fourth" in path.parts:
                    raise OSError("injected publish failure")
                return original_rename(path, target)

            with mock.patch.object(Path, "rename", fail_on_fourth_staged_output):
                with self.assertRaisesRegex(OSError, "injected publish failure"):
                    _publish_month(changed, root, 2024, 1)

            for name in datasets:
                target = root / name / "year=2024" / "month=01"
                self.assertEqual(self.spark.read.parquet(str(target)).first()["value"], 1)
            self.assertFalse(any(path.name.startswith((".staging-", ".backup-")) for path in root.iterdir()))


if __name__ == "__main__":
    unittest.main()
