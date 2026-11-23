# Dataset Card — NYC TLC Yellow Taxi 2024

**Status:** All source files acquired and profiled on 2026-11-23.

## Source and scope

- **Publisher:** NYC Taxi and Limousine Commission (TLC).
- **Data:** Yellow Taxi trip records, January–December 2024, monthly Parquet files.
- **Lookup:** TLC Taxi Zone Lookup Table CSV.
- **Official page:** https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page
- **Field dictionary:** https://www.nyc.gov/assets/tlc/downloads/pdf/data_dictionary_trip_records_yellow.pdf
- **Acquisition:** 2026-11-23 UTC; all 13 downloaded files returned HTTP 200.
- **Terms:** TLC trip-data registry points to NYC.gov Terms of Use. No separate dataset license was confirmed in this review. Cite TLC, keep source files locally, and do not redistribute raw files in Git.
- **Observed trip data:** 41,169,720 rows across 12 files; 693,001,713 bytes of Parquet. The lookup has 265 rows and 4 columns.
- **Integrity:** SHA-256 is recorded for each file in `data/metadata/acquisition_manifest.json`; all 13 hashes were reverified before Spark profiling.
- **Observed schema:** All twelve monthly files have the same 19-column schema. The exact names and Spark physical types are recorded in `data/metadata/observed_source_profile.json`.

## Description and limitations

Records include pickup/drop-off timestamps, taxi-zone IDs, distance, fare components, payment category, vendor and driver-reported passenger counts. TLC states providers submit these records and TLC does not guarantee accuracy. `tip_amount` includes credit-card tips; cash tips are not included. These are Yellow Taxi records, not all NYC travel or all for-hire vehicles.

## Schema notes

See `DATA_DICTIONARY.md` for the official logical field reference and observed physical types. The acquired 2024 schema contains `Airport_fee` (capital A) and does not contain `cbd_congestion_fee`. All fields are nullable in Spark's Parquet schema; null and domain quality must still be measured during processing.

## Planned use

Aggregate demand and duration/fare summaries by month, hour, weekday and taxi zone; report documented quality issues; benchmark local Spark workloads. Dashboard displays aggregates rather than individual trips.

## Acquisition evidence

`data/metadata/acquisition_manifest.json` records URL, acquisition times (UTC), response status, bytes and SHA-256. `data/metadata/observed_source_profile.json` records Spark schema and row count per file. The raw data directory is Git-ignored and the data itself is not redistributed by this project.
