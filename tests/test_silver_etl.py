"""Unit tests for Silver-layer quality rules."""

import sys
import unittest
from datetime import datetime
from pathlib import Path

from pyspark.sql import SparkSession
from pyspark.sql.types import (
    DoubleType,
    IntegerType,
    StringType,
    StructField,
    StructType,
    TimestampNTZType,
)


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from nyc_taxi.silver_etl import add_quality_columns, validate_source_schema


class SilverQualityRuleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spark = (
            SparkSession.builder.appName("silver-quality-unit-tests")
            .master("local[2]")
            .config("spark.ui.enabled", "false")
            .config("spark.sql.shuffle.partitions", "2")
            .getOrCreate()
        )
        cls.spark.sparkContext.setLogLevel("ERROR")

    @classmethod
    def tearDownClass(cls):
        cls.spark.stop()

    def test_quality_reasons_and_flags_preserve_anomalous_rows(self):
        schema = StructType(
            [
                StructField("pickup_datetime", TimestampNTZType(), True),
                StructField("dropoff_datetime", TimestampNTZType(), True),
                StructField("pickup_location_id", IntegerType(), True),
                StructField("dropoff_location_id", IntegerType(), True),
                StructField("pickup_zone_name", StringType(), True),
                StructField("dropoff_zone_name", StringType(), True),
                StructField("trip_distance", DoubleType(), True),
                StructField("fare_amount", DoubleType(), True),
                StructField("total_amount", DoubleType(), True),
            ]
        )
        rows = [
            (
                datetime(2024, 1, 10, 8, 0),
                datetime(2024, 1, 10, 8, 15),
                1,
                2,
                "Zone A",
                "Zone B",
                2.0,
                12.0,
                15.0,
            ),
            (
                datetime(2024, 1, 10, 8, 0),
                datetime(2024, 1, 10, 8, 0),
                1,
                2,
                "Zone A",
                "Zone B",
                0.0,
                -1.0,
                -2.0,
            ),
            (
                datetime(2024, 2, 1, 0, 0),
                datetime(2024, 2, 1, 0, 15),
                1,
                2,
                "Zone A",
                "Zone B",
                1.0,
                10.0,
                12.0,
            ),
            (
                None,
                datetime(2024, 1, 10, 8, 15),
                1,
                2,
                "Zone A",
                "Zone B",
                1.0,
                10.0,
                12.0,
            ),
        ]
        result = (
            add_quality_columns(self.spark.createDataFrame(rows, schema), 2024, 1)
            .select("pickup_date", "quality_reasons", "quality_flags")
            .collect()
        )

        valid = next(row for row in result if row["quality_flags"] == [])
        self.assertEqual(valid["quality_reasons"], [])
        self.assertEqual(valid["quality_flags"], [])

        same_time = next(
            row
            for row in result
            if "NONPOSITIVE_TRIP_DURATION" in row["quality_reasons"]
        )
        self.assertIn("ZERO_TRIP_DISTANCE", same_time["quality_flags"])
        self.assertIn("NEGATIVE_FARE_AMOUNT", same_time["quality_flags"])
        self.assertIn("NEGATIVE_TOTAL_AMOUNT", same_time["quality_flags"])

        outside_month = next(
            row
            for row in result
            if row["pickup_date"] == datetime(2024, 2, 1).date()
        )
        self.assertEqual(outside_month["quality_reasons"], ["PICKUP_OUTSIDE_SOURCE_MONTH"])
        missing_pickup = next(row for row in result if row["pickup_date"] is None)
        self.assertEqual(missing_pickup["quality_reasons"], ["MISSING_PICKUP_DATETIME"])

    def test_source_schema_contract_rejects_missing_columns(self):
        frame = self.spark.createDataFrame(
            [(1,)], StructType([StructField("VendorID", IntegerType(), True)])
        )
        with self.assertRaisesRegex(ValueError, "Source schema does not match"):
            validate_source_schema(frame)


if __name__ == "__main__":
    unittest.main()
