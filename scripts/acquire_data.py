"""Download the selected NYC TLC Yellow Taxi 2024 source files."""

from __future__ import annotations

import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
RAW_DIR = ROOT / "data" / "raw" / "tlc_yellow_2024"
MANIFEST_PATH = ROOT / "data" / "metadata" / "acquisition_manifest.json"
TLC_PAGE = "https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page"
SOURCES = [
    {
        "name": f"yellow_tripdata_2024-{month:02d}.parquet",
        "url": f"https://d37ci6vzurychx.cloudfront.net/trip-data/yellow_tripdata_2024-{month:02d}.parquet",
        "kind": "yellow_taxi_trip_records",
        "year": 2024,
        "month": month,
    }
    for month in range(1, 13)
]
SOURCES.append(
    {
        "name": "taxi_zone_lookup.csv",
        "url": "https://d37ci6vzurychx.cloudfront.net/misc/taxi_zone_lookup.csv",
        "kind": "taxi_zone_lookup",
        "year": None,
        "month": None,
    }
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(source: dict[str, object]) -> dict[str, object]:
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    target = RAW_DIR / str(source["name"])
    partial = target.with_suffix(target.suffix + ".part")
    headers = {"User-Agent": "SIC-BigData-Project/1.0 (reproducible public dataset acquisition)"}
    if partial.exists():
        headers["Range"] = f"bytes={partial.stat().st_size}-"
    started = datetime.now(timezone.utc).isoformat()
    request = Request(str(source["url"]), headers=headers)
    try:
        with urlopen(request, timeout=60) as response:
            status = response.status
            append = status == 206 and partial.exists()
            if status not in (200, 206):
                raise RuntimeError(f"Unexpected HTTP status {status}")
            mode = "ab" if append else "wb"
            with partial.open(mode) as output:
                while True:
                    chunk = response.read(1024 * 1024)
                    if not chunk:
                        break
                    output.write(chunk)
            response_headers = dict(response.headers.items())
    except (HTTPError, URLError, TimeoutError, OSError) as error:
        print(f"FAILED {source['name']}: {error}", file=sys.stderr, flush=True)
        raise

    os.replace(partial, target)
    return {
        **source,
        "publisher": "NYC Taxi and Limousine Commission",
        "catalog_page": TLC_PAGE,
        "download_started_utc": started,
        "download_completed_utc": datetime.now(timezone.utc).isoformat(),
        "http_status": status,
        "content_length_header": response_headers.get("Content-Length"),
        "content_range_header": response_headers.get("Content-Range"),
        "bytes": target.stat().st_size,
        "sha256": sha256_file(target),
        "local_path": str(target.relative_to(ROOT)).replace("\\", "/"),
    }


def main() -> int:
    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    existing: dict[str, dict[str, object]] = {}
    if MANIFEST_PATH.exists():
        payload = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        existing = {item["name"]: item for item in payload.get("files", [])}

    records = []
    for source in SOURCES:
        target = RAW_DIR / str(source["name"])
        old = existing.get(str(source["name"]))
        if target.exists() and old and old.get("sha256") == sha256_file(target):
            print(f"SKIP verified {source['name']} ({target.stat().st_size} bytes)", flush=True)
            records.append(old)
            continue
        print(f"DOWNLOAD {source['name']} from {source['url']}", flush=True)
        record = download(source)
        records.append(record)
        MANIFEST_PATH.write_text(
            json.dumps(
                {
                    "dataset": "NYC TLC Yellow Taxi trip records, calendar year 2024",
                    "terms_reference": "https://www.nyc.gov/main/terms-of-use",
                    "accessed_utc": datetime.now(timezone.utc).isoformat(),
                    "files": records,
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        print(f"SAVED {source['name']} bytes={record['bytes']} sha256={record['sha256']}", flush=True)
    MANIFEST_PATH.write_text(
        json.dumps(
            {
                "dataset": "NYC TLC Yellow Taxi trip records, calendar year 2024",
                "terms_reference": "https://www.nyc.gov/main/terms-of-use",
                "accessed_utc": datetime.now(timezone.utc).isoformat(),
                "files": records,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
