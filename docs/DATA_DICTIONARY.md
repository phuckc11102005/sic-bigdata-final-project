# Data Dictionary

**Status:** Logical source-field reference checked against the acquired 2024 Parquet schema. Physical schema is identical across all twelve months; final Silver casts remain to be implemented.

Source: [TLC Yellow Taxi data dictionary](https://www.nyc.gov/assets/tlc/downloads/pdf/data_dictionary_trip_records_yellow.pdf). TLC states that `cbd_congestion_fee` is added from 2025 onward; it is outside the selected 2024 period.

| Source field | Meaning | Planned treatment |
|---|---|---|
| `VendorID` | TPEP provider code | Categorical; physical type to confirm. |
| `tpep_pickup_datetime` | Meter engagement time | Required timestamp; derive date, hour, weekday and month. |
| `tpep_dropoff_datetime` | Meter disengagement time | Required timestamp; derive duration; flag invalid ordering. |
| `passenger_count` | Driver-reported passenger count | Nullable numeric; profile nulls/ranges, do not impute. |
| `trip_distance` | Meter-reported distance in miles | Numeric; flag negative/impossible values. |
| `RatecodeID` | Final rate code | Categorical; preserve null/unknown codes. |
| `store_and_fwd_flag` | Trip held in vehicle memory before provider transmission | Categorical flag; preserve null/unknown. |
| `PULocationID` | Pickup TLC taxi-zone ID | Required for pickup-zone demand; map and report unmatched IDs. |
| `DOLocationID` | Drop-off TLC taxi-zone ID | Map and report missing/unmatched IDs. |
| `payment_type` | Payment category code | Categorical; preserve unknown codes. |
| `fare_amount` | Meter time-and-distance fare | Numeric; flag negative values. |
| `extra` | Miscellaneous extras/surcharges | Numeric; preserve source values pending domain review. |
| `mta_tax` | MTA tax triggered by metered rate | Numeric. |
| `tip_amount` | Credit-card tip; cash tips excluded | Numeric; document coverage limitation. |
| `tolls_amount` | Total tolls paid | Numeric. |
| `improvement_surcharge` | Improvement surcharge | Numeric. |
| `total_amount` | Passenger charge excluding cash tips | Numeric; flag negative values. |
| `congestion_surcharge` | NYS congestion surcharge | Numeric, potentially null. |
| `Airport_fee` | Pickup fee at LGA/JFK | Raw Parquet field uses this capitalization; numeric, potentially null. Normalize to `airport_fee` in Silver. |
| `cbd_congestion_fee` | MTA congestion relief zone charge from 2025-01-05 | Not expected in 2024; treat as schema deviation if observed. |

## Observed physical schema (Spark)

All fields are nullable in the Parquet metadata. Spark reported these physical types for each of the twelve monthly files: `int` for `VendorID`, `PULocationID`, `DOLocationID`; `timestamp_ntz` for pickup/drop-off datetimes; `bigint` for `passenger_count`, `RatecodeID`, `payment_type`; `string` for `store_and_fwd_flag`; and `double` for `trip_distance`, all fare components, and `Airport_fee`. The full per-file profile and row counts are in `data/metadata/observed_source_profile.json`.

## Derived fields

| Field | Definition |
|---|---|
| `trip_duration_minutes` | Drop-off minus pickup timestamp, in minutes. |
| `pickup_date` | Calendar date from pickup timestamp. |
| `pickup_hour` | Pickup hour, 0–23. |
| `pickup_weekday` | Weekday from pickup timestamp; document timezone semantics. |
| `source_year` / `source_month` | Month represented by the source file; used for reconciliation/partitioning. |
| `quality_reasons` | One or more reason codes for a rejected or flagged row. |
| `pickup_zone_name` / `dropoff_zone_name` | Names joined from official TLC taxi-zone lookup. |
