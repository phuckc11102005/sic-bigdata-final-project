# Dataset Card — NYC TLC Yellow Taxi 2024

**Status:** All source files acquired, profiled, and processed through the Silver layer on 2026-11-23.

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

See `DATA_DICTIONARY.md` for the official logical field reference, observed physical types, and Silver cleaning rules. The acquired 2024 schema contains `Airport_fee` (capital A) and does not contain `cbd_congestion_fee`. All fields are nullable in Spark's Parquet schema; NULL behavior is measured and optional values are preserved.

## Planned use

Aggregate demand and duration/fare summaries by month, hour, weekday and taxi zone; report documented quality issues; benchmark local Spark workloads. Dashboard displays aggregates rather than individual trips.

## Acquisition evidence

`data/metadata/acquisition_manifest.json` records URL, acquisition times (UTC), response status, bytes and SHA-256. `data/metadata/observed_source_profile.json` records Spark schema and row count per file. The raw data directory is Git-ignored and the data itself is not redistributed by this project.

## Full-year Silver observations — 2024

- Input: 41,169,720 rows across 12 Parquet months.
- Accepted: 41,155,786; quarantine: 13,934; exact duplicate copies: 4. Source rows reconcile to accepted plus quarantine.
- Rejection reasons: 13,510 nonpositive trip durations, 420 pickup timestamps outside source month, and 4 exact duplicate copies.
- Each of five optional fields (`passenger_count`, `RatecodeID`, `store_and_fwd_flag`, `congestion_surcharge`, `Airport_fee`) had 4,091,232 NULLs before cleaning (9.9375%) and 4,089,638 NULLs among accepted rows (9.9370%); no imputation was applied.
- Accepted anomaly flags (counts may overlap): 765,175 zero-distance rows, 1,612 distances over 100 miles, 233 durations over 24 hours, 730,965 negative fares, and 609,298 negative total amounts.
- Accepted/rejected Parquet sizes: 1,091,910,157 / 1,076,271 bytes. Full-year ETL elapsed time was 957.174 seconds in Spark local[4].
- A second Spark read of all Silver outputs reconciled the counts; no accepted row had a missing zone name, nonpositive duration, or pickup month inconsistent with its source partition, and no rejected row lacked a reason.

The full-run summary and per-month results are in `results/metrics/phase2_silver_etl.json`; output-read validation is in `results/metrics/phase2_silver_validation.json`.

## Silver pilot observations — January 2024

These are measured pilot results, not estimates for the year:

- Input: 2,964,624 rows; 0 exact duplicate rows.
- Accepted: 2,963,736 rows. Quarantined: 888 rows (870 nonpositive trip durations and 18 pickup timestamps outside the source month).
- Reconciliation passed: input = accepted + quarantine.
- Five optional fields (`passenger_count`, `RatecodeID`, `store_and_fwd_flag`, `congestion_surcharge`, `Airport_fee`) each had 140,162 NULLs before cleaning and 140,051 in accepted output. NULLs were preserved, not imputed.
- All 265 lookup IDs were unique; no accepted January row lacked a pickup or drop-off zone name.
- Non-blocking accepted-row flags: 59,613 zero-distance, 59 distance over 100 miles, 16 duration over 24 hours, 37,443 negative fare, and 35,499 negative total amount. Flag counts may overlap.
- January pilot pipeline time: 100.305 seconds, Spark local[4]. The twelve-month run is tracked separately in `docs/TEST_REPORT.md`; do not extrapolate pilot timing linearly.

Negative monetary values and the other anomaly flags remain in Silver because these flags indicate review cases, not established invalid trips. Monthly output schemas, row counts, NULL rates, and timings are stored in `results/metrics/`.
