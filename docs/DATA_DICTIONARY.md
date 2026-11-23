# Data Dictionary

**Status:** Source fields are checked against the acquired 2024 Parquet schema. Silver casts, derived fields, reject reasons, anomaly flags, and taxi-zone enrichment are implemented in `src/nyc_taxi/silver_etl.py`.

Source: [TLC Yellow Taxi data dictionary](https://www.nyc.gov/assets/tlc/downloads/pdf/data_dictionary_trip_records_yellow.pdf). TLC states that `cbd_congestion_fee` is added from 2025 onward; it is outside the selected 2024 period.

| Source field | Meaning | Planned treatment |
|---|---|---|
| `VendorID` | TPEP provider code | Cast to `int`; retain unknown codes. |
| `tpep_pickup_datetime` | Meter engagement time | Keep as `timestamp_ntz`; required and constrained to the source month; derive date, hour, weekday and month. |
| `tpep_dropoff_datetime` | Meter disengagement time | Keep as `timestamp_ntz`; required and must be after pickup; derive duration. |
| `passenger_count` | Driver-reported passenger count | Cast to `int`; nullable; preserve NULL and source value. |
| `trip_distance` | Meter-reported distance in miles | Cast to `double`; reject NULL/negative values; flag zero and values over 100 miles. |
| `RatecodeID` | Final rate code | Cast to `int`; preserve NULL and unknown codes. |
| `store_and_fwd_flag` | Trip held in vehicle memory before provider transmission | Trim whitespace and uppercase; preserve NULL/unknown values. |
| `PULocationID` | Pickup TLC taxi-zone ID | Cast to `int`; required; enrich with lookup zone/borough; quarantine IDs absent from lookup. |
| `DOLocationID` | Drop-off TLC taxi-zone ID | Cast to `int`; required; enrich with lookup zone/borough; quarantine IDs absent from lookup. |
| `payment_type` | Payment category code | Cast to `int`; preserve NULL and unknown codes. |
| `fare_amount` | Meter time-and-distance fare | Cast to `double`; preserve negative values and flag them for review. |
| `extra` | Miscellaneous extras/surcharges | Numeric; preserve source values pending domain review. |
| `mta_tax` | MTA tax triggered by metered rate | Numeric. |
| `tip_amount` | Credit-card tip; cash tips excluded | Numeric; document coverage limitation. |
| `tolls_amount` | Total tolls paid | Numeric. |
| `improvement_surcharge` | Improvement surcharge | Numeric. |
| `total_amount` | Passenger charge excluding cash tips | Numeric; flag negative values. |
| `congestion_surcharge` | NYS congestion surcharge | Numeric, potentially null. |
| `Airport_fee` | Pickup fee at LGA/JFK | Numeric, potentially null; normalize to `airport_fee` in Silver. |
| `cbd_congestion_fee` | MTA congestion relief zone charge from 2025-01-05 | Not expected in 2024; treat as schema deviation if observed. |

## Observed physical schema (Spark)

All fields are nullable in the Parquet metadata. Spark reported these physical types for each of the twelve monthly files: `int` for `VendorID`, `PULocationID`, `DOLocationID`; `timestamp_ntz` for pickup/drop-off datetimes; `bigint` for `passenger_count`, `RatecodeID`, `payment_type`; `string` for `store_and_fwd_flag`; and `double` for `trip_distance`, all fare components, and `Airport_fee`. The full per-file profile and row counts are in `data/metadata/observed_source_profile.json`.

## Derived fields

| Field | Definition |
|---|---|
| `trip_duration_minutes` | Drop-off minus pickup timestamp, in minutes; calculated without assigning a timezone to source `timestamp_ntz`. |
| `pickup_date` | Calendar date from pickup timestamp. |
| `pickup_hour` | Pickup hour, 0–23. |
| `pickup_weekday` | Spark day-of-week number: Sunday=1 through Saturday=7. |
| `source_year` / `source_month` | Year/month represented by the source file; used for reconciliation and output paths. |
| `quality_reasons` | Array of rejection reason codes; present in quarantine output. |
| `quality_flags` | Array of non-blocking anomaly flags; retained in accepted output. |
| `pickup_zone_name` / `dropoff_zone_name` | Zone names and boroughs joined from the official lookup. |

## Silver cleaning contract

| Rule | Disposition | Rationale and verification |
|---|---|---|
| Missing pickup/drop-off timestamp, missing location ID, missing trip distance | Quarantine with a specific `MISSING_*` reason | Required to establish a valid trip interval, location pair, and distance measure; verify reason count and row reconciliation. |
| Pickup timestamp outside the year/month of its source file | Quarantine as `PICKUP_OUTSIDE_SOURCE_MONTH` | Keeps monthly input provenance and partition semantics consistent; compare timestamp bounds to the filename month. |
| Drop-off timestamp is equal to or earlier than pickup | Quarantine as `NONPOSITIVE_TRIP_DURATION` | A trip interval must have positive duration; verify calculated duration and reject reason. |
| Negative trip distance | Quarantine as `NEGATIVE_TRIP_DISTANCE` | A distance cannot be negative; zero remains accepted but flagged because zero may be a boundary/measurement case. |
| Pickup/drop-off ID absent from the unique official zone lookup | Quarantine with `UNKNOWN_*_ZONE_ID` | Prevents silently unmapped locations; check both joined zone names on accepted rows. |
| Exact duplicate source row | Keep one copy in deduplicated input; send each extra copy to quarantine as `DUPLICATE_EXACT` | Avoids double counting without silently discarding rows; include duplicate extras in source/accepted/rejected reconciliation. |
| NULL in optional fields (including passenger count, rate code, flags, surcharges) | Preserve NULL; do not impute | Source does not provide a defensible replacement value; compare per-column NULL counts/rates before and after. |
| Zero distance, distance over 100 miles, duration over 24 hours, or negative fare/total | Keep the structurally valid trip and attach a `quality_flags` code | These are reviewable anomalies, not proof that the submitted trip is invalid; count flags separately and do not silently exclude them from demand counts. |
| String flag casing/whitespace and source field naming | Trim/uppercase the flag and use lowercase snake_case Silver names | Makes categorical values and schema consistent; validate output schema and normalized values. |
