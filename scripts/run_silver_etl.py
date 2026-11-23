"""Run the Silver ETL for one 2024 month or all twelve months."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from nyc_taxi.silver_etl import main


if __name__ == "__main__":
    raise SystemExit(main())
