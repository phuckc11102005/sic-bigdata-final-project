"""Inspect acquired TLC sources and record observed schemas and row counts."""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from pyspark.sql import SparkSession


ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data" / "raw" / "tlc_yellow_2024"
MANIFEST = ROOT / "data" / "metadata" / "acquisition_manifest.json"
OUTPUT = ROOT / "data" / "metadata" / "observed_source_profile.json"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def main() -> None:
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))
    spark = (
        SparkSession.builder.appName("nyc-taxi-source-profile")
        .master("local[4]")
        .config("spark.sql.shuffle.partitions", "8")
        .config("spark.driver.memory", "4g")
        .config("spark.ui.enabled", "false")
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("WARN")
    observed = []
    try:
        for entry in manifest["files"]:
            path = ROOT / entry["local_path"]
            actual_hash = sha256_file(path)
            if actual_hash != entry["sha256"]:
                raise ValueError(f"Checksum mismatch: {path.name}")
            if path.suffix == ".parquet":
                frame = spark.read.parquet(str(path))
                rows = frame.count()
                schema = [
                    {"name": field.name, "type": field.dataType.simpleString(), "nullable": field.nullable}
                    for field in frame.schema.fields
                ]
            else:
                frame = spark.read.option("header", True).option("inferSchema", True).csv(str(path))
                rows = frame.count()
                schema = [
                    {"name": field.name, "type": field.dataType.simpleString(), "nullable": field.nullable}
                    for field in frame.schema.fields
                ]
            observed.append(
                {
                    "name": entry["name"],
                    "kind": entry["kind"],
                    "bytes": path.stat().st_size,
                    "sha256_verified": actual_hash,
                    "row_count": rows,
                    "columns": schema,
                }
            )
            print(f"PROFILED {path.name}: rows={rows:,}, columns={len(schema)}", flush=True)
    finally:
        spark.stop()

    trip_files = [item for item in observed if item["kind"] == "yellow_taxi_trip_records"]
    month_count = len(trip_files)
    trip_rows = sum(item["row_count"] for item in trip_files)
    trip_bytes = sum(item["bytes"] for item in trip_files)
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    result = {
        "profiled_at_utc": datetime.now(timezone.utc).isoformat(),
        "engine": "Apache Spark local[4]",
        "source_manifest": "data/metadata/acquisition_manifest.json",
        "verified_file_count": len(observed),
        "trip_month_file_count": month_count,
        "trip_row_count": trip_rows,
        "trip_file_bytes": trip_bytes,
        "files": observed,
    }
    OUTPUT.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(
        f"SUMMARY trip_months={month_count} rows={trip_rows:,} bytes={trip_bytes:,} "
        f"profile={OUTPUT.relative_to(ROOT)}",
        flush=True,
    )


if __name__ == "__main__":
    main()
