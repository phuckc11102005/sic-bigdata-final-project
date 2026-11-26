# Data Dictionary

**Status:** Source fields are checked against the acquired 2024 Parquet schema. Silver cleaning and the Phase 3 Gold contract are implemented in `src/nyc_taxi/` and verified against 2024 Silver inputs.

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

## Gold analytics contract

Gold reads only Silver Parquet under `data/silver/year=2024/month=MM/{accepted,rejected}/`. The job never reads raw TLC trip files and does not collect trip-level records to the driver. Each dataset is Parquet, stored in a month-scoped Hive-style path `data/gold/<dataset>/year=2024/month=MM/`; rerunning a month replaces that month rather than appending.

All time keys use the local, timezone-naive pickup timestamp in Silver. `pickup_weekday` follows Spark numbering (Sunday=1 through Saturday=7). `source_year` and `source_month` identify the Silver source partition, while `pickup_date` and `pickup_hour` are pickup calendar values.

### Demand datasets

| Dataset | Grain (one row per distinct key) | Key schema |
|---|---|---|
| `demand_by_time` | Source year/month + pickup date + pickup hour + weekday | `source_year int`, `source_month int`, `pickup_date date`, `pickup_hour int`, `pickup_weekday int` |
| `demand_by_pickup_zone` | Time grain + pickup zone ID, name and borough | Time keys + `pickup_location_id int`, `pickup_zone_name string`, `pickup_borough string` |
| `demand_by_dropoff_zone` | Time grain + drop-off zone ID, name and borough | Time keys + `dropoff_location_id int`, `dropoff_zone_name string`, `dropoff_borough string` |

The drop-off-zone dataset is grouped by the trip's **pickup** date/hour/weekday, not arrival time; it answers which drop-off zones receive trips that started in a given pickup time bucket. Zone names and boroughs come from the enriched Silver rows.

All demand datasets share these measure fields:

| Field | Type | Formula / unit |
|---|---|---|
| `trip_count` | `bigint` | Count of accepted Silver trip rows in the grain. |
| `total_trip_distance_miles` | `double` | Sum of non-NULL `trip_distance`, miles. |
| `avg_trip_distance_miles` | `double` | Average of non-NULL `trip_distance`, miles. |
| `total_trip_duration_minutes` | `double` | Sum of non-NULL `trip_duration_minutes`, minutes. |
| `avg_trip_duration_minutes` | `double` | Average of non-NULL `trip_duration_minutes`, minutes. |
| `reported_passenger_count` | `bigint` | Sum of known, non-NULL driver-reported passenger counts; not an imputed estimate. |
| `total_fare_amount` | `double` | Sum of non-NULL `fare_amount`, USD. |
| `total_tip_amount` | `double` | Sum of non-NULL `tip_amount`, USD; cash tips are absent from this TLC field. |
| `total_amount` | `double` | Sum of non-NULL `total_amount`, USD. |

Spark `sum` and `avg` ignore NULL inputs; if a measure has no non-NULL values for a group, its result remains NULL. Counts count records, independent of optional measure NULLs. No measure is imputed or winsorized. Accepted rows carrying any `quality_flags` remain included in demand totals; negative and outlier monetary/distance/duration values are included as recorded, and are separately visible in the quality summary. Consequently financial sums are descriptive source totals, not audited revenue.

### Quality dataset

`quality_summary` has one row per source month, category and code:

| Field | Type | Meaning |
|---|---|---|
| `source_year` | `int` | Silver source year. |
| `source_month` | `int` | Silver source month. |
| `quality_category` | `string` | One of `accepted_records`, `rejected_records`, `rejection_reason`, `accepted_anomaly_flag`, `accepted_null_values`, `rejected_null_values`. |
| `quality_code` | `string` | Total code (`ALL_ACCEPTED` / `ALL_REJECTED`), Silver reason/flag code, or nullable field name. |
| `record_count` | `bigint` | Rows with that status/reason/flag, or NULLs for that field. |
| `denominator_count` | `bigint` | Source rows, rejected rows, accepted rows, or category-specific accepted/rejected row count. |
| `record_rate` | `double` | `record_count / denominator_count`; NULL if the denominator is zero. |

Accepted/rejected record rates use all Silver rows in the month as denominator. Each rejection reason uses rejected rows; a row may carry multiple reason codes, so reason counts are not mutually exclusive. Each anomaly flag uses accepted rows; flagged records are retained and may carry several flags. NULL-value categories count these five optional fields separately in accepted and rejected Silver: `passenger_count`, `ratecode_id`, `store_and_fwd_flag`, `congestion_surcharge`, and `airport_fee`. Their denominator is the respective accepted or rejected count. Rates are fractions from 0 to 1 (multiply by 100 for percent); zero-denominator rates are NULL.

The run validates all three demand schemas and the quality schema against this contract, checks each demand `trip_count` sum against accepted Silver, and reconciles monthly total/reason/flag/NULL counts against a fresh Spark read of Silver and Gold Parquet.
