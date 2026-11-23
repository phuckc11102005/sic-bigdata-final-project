"""Regression checks for the acquired TLC source manifest/profile."""

import hashlib
import json
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "data" / "metadata" / "acquisition_manifest.json"
PROFILE = ROOT / "data" / "metadata" / "observed_source_profile.json"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


class SourceProfileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
        cls.profile = json.loads(PROFILE.read_text(encoding="utf-8"))

    def test_manifest_contains_complete_2024_scope(self):
        trips = [item for item in self.manifest["files"] if item["kind"] == "yellow_taxi_trip_records"]
        months = sorted(item["month"] for item in trips)
        self.assertEqual(months, list(range(1, 13)))
        self.assertEqual(len(self.manifest["files"]), 13)
        self.assertEqual(sum(item["kind"] == "taxi_zone_lookup" for item in self.manifest["files"]), 1)

    def test_all_downloaded_files_match_recorded_hash_and_size(self):
        for item in self.manifest["files"]:
            with self.subTest(file=item["name"]):
                path = ROOT / item["local_path"]
                self.assertTrue(path.is_file())
                self.assertEqual(path.stat().st_size, item["bytes"])
                self.assertEqual(sha256_file(path), item["sha256"])

    def test_trip_profiles_cover_each_month_and_reconcile_rows(self):
        trips = [item for item in self.profile["files"] if item["kind"] == "yellow_taxi_trip_records"]
        months = sorted(int(Path(item["name"]).stem.rsplit("-", 1)[1]) for item in trips)
        self.assertEqual(months, list(range(1, 13)))
        self.assertEqual(self.profile["trip_month_file_count"], 12)
        self.assertEqual(self.profile["trip_row_count"], sum(item["row_count"] for item in trips))
        self.assertTrue(all(item["row_count"] > 0 for item in trips))

    def test_monthly_schema_is_consistent_and_contains_required_fields(self):
        trips = [item for item in self.profile["files"] if item["kind"] == "yellow_taxi_trip_records"]
        schemas = [tuple((field["name"], field["type"]) for field in item["columns"]) for item in trips]
        self.assertEqual(len(set(schemas)), 1)
        names = {name for name, _ in schemas[0]}
        self.assertTrue(
            {
                "VendorID",
                "tpep_pickup_datetime",
                "tpep_dropoff_datetime",
                "trip_distance",
                "PULocationID",
                "DOLocationID",
                "fare_amount",
                "total_amount",
                "Airport_fee",
            }.issubset(names)
        )
        self.assertNotIn("cbd_congestion_fee", names)

    def test_zone_lookup_profile_is_readable(self):
        lookup = [item for item in self.profile["files"] if item["kind"] == "taxi_zone_lookup"]
        self.assertEqual(len(lookup), 1)
        self.assertEqual(lookup[0]["row_count"], 265)
        self.assertEqual(len(lookup[0]["columns"]), 4)


if __name__ == "__main__":
    unittest.main()
