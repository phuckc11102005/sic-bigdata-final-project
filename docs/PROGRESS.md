# Project Progress

**Current phase:** Phase 2 — Silver data cleaning and validation complete. Phase 3 — Gold analytics is next.
**Updated:** 2026-11-23.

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

## Known issues and risks

- A full-row exact comparison attempt for rerun testing exhausted Java heap during the comparison shuffle; both ETL reruns completed with identical counts. Staging/overwrite was separately exercised twice, with stable counts and no leftover staging/backup directories. Exact whole-output equality is not claimed.
- Five optional fields remain roughly 9.94% NULL. Do not silently impute them in Gold; use field-specific aggregation rules.
- Negative fares/totals and other outlier cases remain accepted with flags; downstream financial analysis must decide how to treat them.
- TLC cautions submitted records may be inaccurate; direct dataset license remains unconfirmed. Keep raw source local and excluded from distribution.
- Silver does not establish multi-node scaling. Gold, benchmark comparisons, dashboard, final report, and slides are **NOT RUN**.

## Git and handoff

- Current branch is `main`, tracking `origin/main`; latest commit observed before Phase 2 edits: `1f54bb3 docs: record Phase 1 evidence and status`.
- Phase 2 changes and evidence are local and uncommitted. No GitHub repository was created and no push was performed in this phase.
- Raw data and Silver output remain excluded from Git. Metrics and logs are kept under `results/`.
- `docs/DECISIONS.md` and `docs/NEXT_STEPS.md` were not present; current decisions and next work are captured in `docs/IMPLEMENTATION_PLAN.md`, this file, and `docs/TEST_REPORT.md`.

## Next steps

1. Define and implement Gold aggregates for demand by time and taxi zone, with accepted-row and quality-count reconciliation.
2. Test Gold outputs against Silver counts and document query schemas.
3. Execute planned workload/format experiments on fixed inputs; record repetitions, timings, file sizes, cache conditions, and local-machine limitations.
4. Build the dashboard only from verified Gold outputs, then complete the Vietnamese report and presentation.
5. Before any commit/push, inspect the current staged/unstaged scope and confirm the GitHub action with the user.
