# Project Progress

**Current phase:** Phase 4 — controlled experiments complete; Phase 3 Gold is complete. Phase 5 has not started.
**Updated:** 2026-11-26.

## Completed

### Phase 1 — source and environment

- Acquired the 12 official TLC 2024 Yellow Taxi Parquet files and zone lookup; source hashes, bytes, schemas, and row counts are recorded.
- Profiled all monthly schemas with Spark: 19 consistent source fields, 41,169,720 trip rows, and 265 lookup rows.
- Verified source acquisition and profiling with 5/5 tests.

### Phase 2 — Silver contract and processing

- Inspected actual January data before defining reject rules, optional NULL treatment, duplicate handling, and anomaly flags. Full rules and reason codes are in `docs/DATA_DICTIONARY.md`.
- Implemented `src/nyc_taxi/silver_etl.py` and `scripts/run_silver_etl.py`: Spark schema contract, lowercase typed Silver fields, timestamp/duration/calendar derivations, zone enrichment, exact-duplicate quarantine, reject reasons, non-blocking quality flags, per-month metrics, and staging/overwrite publishing.
- January pilot passed row reconciliation; then processed all 12 months. A fresh Spark read of all output Parquet confirmed schemas and aggregate counts.
- Final regression/unit suite: **7/7 PASS in 13.942 seconds**.

## Full-year Silver results

- Input: **41,169,720** rows.
- Accepted: **41,155,786** rows.
- Quarantined: **13,934** rows; **4** exact duplicate copies retained with reason codes.
- Reconciliation: `41,169,720 = 41,155,786 + 13,934`, and each month reconciles.
- Reject reasons: 13,510 nonpositive durations; 420 pickups outside the source month; 4 exact duplicate copies.
- Five optional fields each had 4,091,232 NULLs before cleaning (9.9375%) and 4,089,638 among accepted rows (9.9370%); values were not imputed.
- Accepted zones were fully mapped; no accepted rows had invalid duration/month membership; all quarantine rows had reasons.
- Accepted output: 1,091,910,157 bytes. Quarantine output: 1,076,271 bytes.
- Full-year pipeline elapsed: **957.174 seconds** (15 min 57.174 sec), Spark local[4], container cap 4 CPU / 8 GB. This is a local single-machine result, not a cluster/scaling claim.
- Outputs: `data/silver/year=2024/month=MM/{accepted,rejected}/`.
- Evidence: `results/logs/phase2_full_etl.log`, `results/logs/phase2_silver_validation.log`, `results/metrics/phase2_silver_etl.json`, `results/metrics/phase2_silver_validation.json`, `results/metrics/phase2_january_rerun_validation.json`.

## Phase 3 — Gold analytics

- Implemented four rerunnable Gold Parquet datasets from Silver accepted/rejected only: `demand_by_time`, `demand_by_pickup_zone`, `demand_by_dropoff_zone`, and `quality_summary`.
- Defined grain, exact schema, measure formulas, NULL/anomaly semantics, and year/month output layout in `docs/DATA_DICTIONARY.md`.
- Demand grain is pickup date/hour/weekday; zone tables additionally group by the corresponding zone. The drop-off table uses the trip's pickup time bucket and measures destinations for those trips.
- `quality_summary` records accepted/rejected totals, reason and anomaly-flag counts, plus accepted/rejected NULL counts and rates for the five optional fields. It preserves overlap semantics for multi-reason / multi-flag records.
- January pilot: accepted **2,963,736**, rejected **888**; demand row counts were 744 time, 77,507 pickup-zone, and 116,056 drop-off-zone; quality summary 19 rows. ETL **32.054 sec**, Spark reread validation **10.795 sec**; PASS.
- Full-year Gold: accepted **41,155,786**, rejected **13,934**; every one of 12 months reconciled. Output rows: 8,783 time, 1,061,640 pickup-zone, 1,456,932 drop-off-zone, and 231 quality rows. Parquet bytes respectively 597,910; 44,815,056; 58,880,779; and 151,681 (**104,445,426 bytes total**).
- Full-year ETL elapsed **281.361 sec**; fresh Spark read validation elapsed **76.519 sec**. All 10 monthly checks passed, including exact schema contracts, demand counts, accepted/rejected totals, reasons, flags, NULL counts and quality rates.
- Regression/unit suite: **9/9 PASS in 33.430 sec**. It includes Gold aggregate/null semantics and injected publish-failure rollback preservation.
- Evidence: `results/logs/phase3_gold_pilot_2024-01.log`, `phase3_gold_pilot_validation_2024-01.log`, `phase3_gold_full_etl.log`, `phase3_gold_full_validation.log`, `phase3_tests.log`; metrics in `results/metrics/phase3_gold_etl.json` and `phase3_gold_validation.json`.

## Phase 4 — controlled experiments (complete)

- Added `src/nyc_taxi/experiments.py` and `scripts/run_experiments.py`; workloads use existing Silver accepted Parquet only and reuse the three Gold demand aggregations. No Silver or Gold ETL is rerun.
- Fixed month windows: Jan; Jan–Mar; Jan–Jun; Jan–Dec. Default is three repetitions. Each output records input/output rows, bytes/part counts, stage timings, Spark/container/runtime configuration, session startup and explicit uncontrolled OS cache state.
- Format comparison stages both CSV and Parquet from the same 17-column January Silver demand projection; CSV uses the explicit projected-Parquet schema. Output schemas, rows and aggregate measures are checked for every pair. Temporary format/output artifacts are cleaned after metrics are saved.
- Final regression suite: **18/18 PASS in 41.858 seconds** (`results/logs/phase4_tests.log`).
- Scaling: all four month windows completed three repetitions each (12 total). Median elapsed: 18.229s (1 month), 33.058s (3), 71.395s (6), 118.400s (12); 12-month input 41,155,786 rows / 1,091,910,157 bytes; three-demand output 2,527,355 rows / 96,917,481 bytes. Suite elapsed 760.726s.
- Format comparison: 3 paired repetitions, 2,963,736 input rows in both formats, all aggregate comparisons PASS. Projected Parquet 37,949,698 bytes; CSV 356,776,992 bytes. Median measured read 3.207s / 6.989s and total measured run 14.461s / 18.364s (Parquet / CSV). Suite elapsed 146.365s including 23.689s format preparation.
- Environment was Spark/PySpark 4.3.0, Python 3.10.12, Java 21.0.13, local[4], 4 CPU / 8 GiB, 8 shuffle partitions. Each invocation used one Spark/JVM session; OS/page cache was uncontrolled. Results are local observations only, not distributed scaling.

### Failures and recovery

- Corrected a Spark boolean configuration lookup failure. A later scaling attempt completed nine measurements, then hit JVM `OutOfMemoryError` at 12 months with `MEMORY_AND_DISK`; `DISK_ONLY` persistence completed the full suite without changing resource limits.
- Initial CSV attempt failed on array-valued `quality_flags`; the demand-only projection resolved it. A completed comparison using asymmetric full-Parquet versus projected-CSV inputs was archived as **SUPERSEDED** and excluded from conclusions. The final equal-projection comparison passed all pairs.
- Corrected the Spark configuration helper's missing return and moved metrics validation onto the reachable execution path. Runtime identifiers missing from the prior scaling metrics were backfilled from a direct same-container observation; scaling times and outputs were not altered.
- Primary evidence: `results/metrics/phase4_scaling_experiment.json`, `results/metrics/phase4_format_comparison.json`, and matching logs under `results/logs/`. Failure and superseded evidence remain alongside these files. Benchmark temp directories were cleaned.

## Known issues and risks

- A full-row exact comparison attempt for rerun testing exhausted Java heap during the comparison shuffle; both ETL reruns completed with identical counts. Staging/overwrite was separately exercised twice, with stable counts and no leftover staging/backup directories. Exact whole-output equality is not claimed.
- Five optional fields remain roughly 9.94% NULL. Gold reports their accepted/rejected NULL counts/rates and does not impute them.
- Negative fares/totals and other outlier cases remain accepted with flags; downstream financial analysis must decide how to treat them.
- TLC cautions submitted records may be inaccurate; direct dataset license remains unconfirmed. Keep raw source local and excluded from distribution.
- Spark is local single-machine; these benchmarks do not establish multi-node scaling or general performance. Dashboard, final report, and slides are **NOT RUN**.
- Docker Desktop and the existing Spark Compose service were initially stopped; started for this work and recovered without installation/configuration changes. See `results/logs/phase3_environment_recovery.log`.

## Git and handoff

- Current branch is `main`, tracking `origin/main`; Phase 2 merge commit is `3a1cc03`.
- Phase 3 code, docs and evidence are local and uncommitted. No GitHub repository was created and no push was performed.
- Raw data and Silver output remain excluded from Git. Metrics and logs are kept under `results/`.
- `docs/DECISIONS.md` and `docs/NEXT_STEPS.md` were not present; current decisions and next work are captured in `docs/IMPLEMENTATION_PLAN.md`, this file, and `docs/TEST_REPORT.md`.

## Next steps

1. Phase 4 is complete; no Silver/Gold rerun is needed. Proceed to Phase 5 only when authorized.
2. Build the dashboard only from verified Gold outputs and test empty/error states.
3. Complete the Vietnamese report and presentation using saved results in Phase 6.
4. Before any commit/push, inspect staged/unstaged scope and request the user's separate confirmation for GitHub actions.
