"""Run controlled Silver workload-size or CSV-versus-Parquet experiments."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from nyc_taxi.experiments import main


if __name__ == "__main__":
    raise SystemExit(main())
