"""Focused tests for benchmark workload selection, reconciliation, and safety."""

import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from pyspark.sql import SparkSession, functions as F
from pyspark.sql.types import (
    ArrayType,
    DateType,
    DoubleType,
    IntegerType,
    StringType,
    StructField,
    StructType,
)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from nyc_taxi.experiments import (
    DEMAND_GROUPS,
    DEMAND_INPUT_COLUMNS,
    METRIC_FIELDS,
    BenchmarkBlocked,
    _cleanup_run_directory,
    _demand_input_frame,
    _new_run_directory,
    _spark_configuration,
    _runtime_versions,
    compare_aggregate_frames,
    select_workload_months,
    validate_run_metrics,
    validate_runtime_capacity,
)
from nyc_taxi.gold_etl import _demand_metrics


class ExperimentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spark = (
            SparkSession.builder.appName("experiment-unit-tests")
            .master("local[2]")
            .config("spark.ui.enabled", "false")
            .config("spark.sql.shuffle.partitions", "2")
            .getOrCreate()
        )
        cls.spark.sparkContext.setLogLevel("ERROR")

    @classmethod
    def tearDownClass(cls):
        cls.spark.stop()

    def _accepted_rows(self):
        schema = StructType(
            [
                StructField("source_year", IntegerType(), False),
                StructField("source_month", IntegerType(), False),
                StructField("pickup_date", DateType(), False),
                StructField("pickup_hour", IntegerType(), False),
                StructField("pickup_weekday", IntegerType(), False),
                StructField("pickup_location_id", IntegerType(), False),
                StructField("pickup_zone_name", StringType(), False),
                StructField("pickup_borough", StringType(), False),
                StructField("dropoff_location_id", IntegerType(), False),
                StructField("dropoff_zone_name", StringType(), False),
                StructField("dropoff_borough", StringType(), False),
                StructField("trip_distance", DoubleType(), False),
                StructField("trip_duration_minutes", DoubleType(), False),
                StructField("passenger_count", IntegerType(), True),
                StructField("fare_amount", DoubleType(), False),
                StructField("tip_amount", DoubleType(), False),
                StructField("total_amount", DoubleType(), False),
            ]
        )
        rows = [
            (2024, 1, date(2024, 1, 2), 8, 3, 1, "A", "Manhattan", 2, "B", "Queens", 2.0, 10.0, 1, 10.0, 2.0, 12.0),
            (2024, 1, date(2024, 1, 2), 8, 3, 1, "A", "Manhattan", 3, "C", "Queens", 4.0, 20.0, None, 20.0, 3.0, 23.0),
        ]
        return self.spark.createDataFrame(rows, schema)

    def test_fixed_workload_month_ranges_and_invalid_selection(self):
        self.assertEqual(select_workload_months("1_month"), [1])
        self.assertEqual(select_workload_months("3_months"), [1, 2, 3])
        self.assertEqual(select_workload_months("6_months"), [1, 2, 3, 4, 5, 6])
        self.assertEqual(select_workload_months("12_months"), list(range(1, 13)))
        with self.assertRaises(ValueError):
            select_workload_months("2_months")

    def test_gold_equivalent_aggregate_reconciles_to_input_rows(self):
        accepted = self._accepted_rows()
        input_rows = accepted.count()
        for keys in DEMAND_GROUPS.values():
            result = _demand_metrics(accepted, keys)
            self.assertEqual(result.agg({"trip_count": "sum"}).first()[0], input_rows)

    def test_csv_and_parquet_aggregations_have_identical_rows_and_measures(self):
        accepted = _demand_input_frame(
            self._accepted_rows().withColumn(
                "quality_flags",
                F.array(F.lit("FLAG")).cast(ArrayType(StringType())),
            )
        )
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            parquet_path, csv_path = root / "parquet", root / "csv"
            accepted.write.mode("errorifexists").parquet(str(parquet_path))
            accepted.write.mode("errorifexists").option("header", "true").csv(str(csv_path))
            parquet_input = self.spark.read.parquet(str(parquet_path))
            csv_input = (
                self.spark.read.schema(accepted.schema)
                .option("header", "true")
                .option("mode", "FAILFAST")
                .csv(str(csv_path))
            )
            self.assertEqual(parquet_input.columns, DEMAND_INPUT_COLUMNS)
            self.assertEqual(csv_input.columns, DEMAND_INPUT_COLUMNS)
            self.assertEqual(parquet_input.count(), csv_input.count())
            for name, keys in DEMAND_GROUPS.items():
                result = compare_aggregate_frames(
                    _demand_metrics(parquet_input, keys),
                    _demand_metrics(csv_input, keys),
                    keys,
                )
                self.assertTrue(result["passed"], f"{name}: {result}")

    def test_csv_projection_uses_only_gold_demand_columns(self):
        source = self._accepted_rows().withColumn(
            "quality_flags",
            F.array(F.lit("FLAG")).cast(ArrayType(StringType())),
        )
        projected = _demand_input_frame(source)
        self.assertEqual(projected.columns, DEMAND_INPUT_COLUMNS)
        self.assertNotIn("quality_flags", projected.columns)
        self.assertEqual(projected.count(), source.count())

    def test_benchmark_metrics_contract_rejects_missing_fields(self):
        run = {key: None for key in METRIC_FIELDS}
        validate_run_metrics(run)
        run.pop("input_bytes")
        with self.assertRaisesRegex(ValueError, "input_bytes"):
            validate_run_metrics(run)

    def test_runtime_versions_are_populated_for_metrics(self):
        versions = _runtime_versions(self.spark)
        self.assertEqual(versions["spark"], self.spark.version)
        for field in ("pyspark", "python", "java", "platform"):
            self.assertTrue(versions[field], field)

    def test_spark_configuration_is_reported(self):
        configuration = _spark_configuration(self.spark)
        self.assertEqual(configuration["spark.master"], self.spark.sparkContext.master)
        self.assertTrue(configuration["spark.sql.shuffle.partitions"])

    def test_each_rerun_gets_a_new_temp_output_directory(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            with mock.patch("nyc_taxi.experiments.TEMP_ROOT", root):
                first = _new_run_directory(root, "scaling")
                sentinel = first / "previous-output"
                sentinel.write_text("keep", encoding="utf-8")
                second = _new_run_directory(root, "scaling")
                self.assertNotEqual(first, second)
                self.assertEqual(sentinel.read_text(encoding="utf-8"), "keep")
                _cleanup_run_directory(first)
                self.assertTrue(second.is_dir())
                _cleanup_run_directory(second)

    def test_insufficient_disk_or_container_resources_are_blocked(self):
        with self.assertRaises(BenchmarkBlocked):
            from nyc_taxi.experiments import _disk_preflight

            _disk_preflight(Path(tempfile.gettempdir()), 10**30)
        with self.assertRaises(BenchmarkBlocked):
            validate_runtime_capacity("local[4]", 2.0, 8 * 1024**3)
        with self.assertRaises(BenchmarkBlocked):
            validate_runtime_capacity("local[2]", 4.0, 8 * 1024**3)
        with self.assertRaises(BenchmarkBlocked):
            validate_runtime_capacity("local[4]", 4.0, 4 * 1024**3)


if __name__ == "__main__":
    unittest.main()
