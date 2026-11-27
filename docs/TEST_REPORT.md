# Test Report — Phase 1 and Phase 2

**Run date:** 2026-11-23
**Environment:** Windows 11; Docker Compose; `apache/spark:4.3.0-java21-python3`; Java 21.0.13; Python 3.10.12; Spark/PySpark 4.3.0; local Spark `local[4]`; container limit 4 CPU / 8 GB RAM.

## Phase 1 — source acquisition and profile

| Test group | Result | Evidence |
|---|---|---|
| TLC acquisition | PASS — 13 files; HTTP 200 recorded; SHA-256 and size recorded | `data/metadata/acquisition_manifest.json` |
| Spark source profile | PASS — 12 trip files read; 41,169,720 rows; 19 consistent fields; 265-row zone lookup | `data/metadata/observed_source_profile.json` |
| Regression tests | PASS — 5/5 | `results/logs/phase1_tests.log` |

## Phase 2 — January pilot

The January Parquet was profiled before defining cleaning rules, then processed before running the full-year job.

| Measure | Observed |
|---|---:|
| Source rows | 2,964,624 |
| Exact duplicate source rows | 0 |
| Accepted | 2,963,736 |
| Quarantined | 888 |
| Reject reasons | 870 nonpositive durations; 18 pickups outside January |
| Zone lookup | 265 unique IDs; 0 accepted rows without either zone name |
| ETL time | 100.305 seconds for the initial pilot pipeline run |
| Row reconciliation | PASS — source = accepted + quarantined |

The five optional fields `passenger_count`, `RatecodeID`, `store_and_fwd_flag`, `congestion_surcharge`, and `Airport_fee` each had 140,162 NULLs before cleaning and 140,051 among accepted rows. Their NULL rates were 4.7278% before and 4.7255% after; missing values were preserved.

## Full-year Silver ETL

All twelve months were processed after the January pilot passed. `results/logs/phase2_full_etl.log` records the execution; `results/metrics/phase2_silver_etl.json` contains the reconciled run summary and monthly detail.

| Month | Source rows | Accepted | Quarantined | Exact duplicate copies |
|---|---:|---:|---:|---:|
| 2024-01 | 2,964,624 | 2,963,736 | 888 | 0 |
| 2024-02 | 3,007,526 | 3,006,707 | 819 | 1 |
| 2024-03 | 3,582,628 | 3,581,477 | 1,151 | 0 |
| 2024-04 | 3,514,289 | 3,513,191 | 1,098 | 0 |
| 2024-05 | 3,723,833 | 3,722,653 | 1,180 | 0 |
| 2024-06 | 3,539,193 | 3,538,002 | 1,191 | 0 |
| 2024-07 | 3,076,903 | 3,075,787 | 1,116 | 1 |
| 2024-08 | 2,979,183 | 2,978,114 | 1,069 | 0 |
| 2024-09 | 3,633,030 | 3,631,820 | 1,210 | 0 |
| 2024-10 | 3,833,771 | 3,832,727 | 1,044 | 2 |
| 2024-11 | 3,646,369 | 3,644,458 | 1,911 | 0 |
| 2024-12 | 3,668,371 | 3,667,114 | 1,257 | 0 |
| **Total** | **41,169,720** | **41,155,786** | **13,934** | **4** |

The total elapsed time is one full-year local run (15 minutes 57.174 seconds), not a cluster benchmark. Total source trip Parquet size was 693,001,713 bytes. Accepted Parquet is 1,091,910,157 bytes; quarantine Parquet is 1,076,271 bytes.

### Quality and output validation

- Rejection reason counts: `NONPOSITIVE_TRIP_DURATION` 13,510; `PICKUP_OUTSIDE_SOURCE_MONTH` 420; `DUPLICATE_EXACT` 4. The per-row reason arrays and accepted/rejected counts reconcile for every month.
- For each of five optional fields, NULL count was 4,091,232 before cleaning (9.9375%) and 4,089,638 among accepted rows (9.9370%). No imputation was applied.
- Accepted anomaly flags (counts may overlap): zero distance 765,175; distance over 100 miles 1,612; duration over 24 hours 233; negative fare 730,965; negative total 609,298. These rows remain accepted and flagged.
- Accepted schema has 30 fields; rejected schema has 31 fields, including `quality_reasons`. Timestamp fields remain `timestamp_ntz`; derived date/hour/weekday and duration types were verified.
- A second Spark read of all 24 output datasets counted 41,155,786 accepted and 13,934 quarantined rows. It found 0 accepted rows with missing zone names, nonpositive duration, or pickup month inconsistent with source; 0 rejected rows lacked a reason. PASS — `results/metrics/phase2_silver_validation.json`.
- Unit/regression suite: **7/7 PASS in 13.942 seconds** — `results/logs/phase2_tests.log`.
- Staging/rerun: two repeated January runs on an isolated output root wrote the same 2,963,736 accepted and 888 rejected rows; no staging/backup directories remained. The final atomic-overwrite run on the real January partition also reconciled. Evidence: `results/metrics/phase2_january_rerun_validation.json`, `results/logs/phase2_atomic_rerun.log`, `results/logs/phase2_january_atomic_rerun.log`.

## Failures and fixes

- The first full-row equality comparison for rerun verification exhausted the Spark Java heap during the comparison shuffle; both ETL reruns had already completed with stable counts. Staging/overwrite behavior was then tested using repeated January runs and output row counts. Exact whole-dataset equality remains unverified.
- An initial post-run output check compared the twelve-month outputs to a one-month summary overwritten by a pilot command. The metrics writer was corrected so month/alternate-output runs use separate summary files; the full-year rollup was rebuilt from the twelve monthly metrics and full-run log. A subsequent Spark reread passed all full-year checks.
- The first Docker command during setup had failed because Docker Desktop was stopped; starting the existing service resolved it. No software or system configuration was installed/changed during these tests.

## Phase 3 — Gold analytics

**Run date:** 2026-11-26
**Environment:** Existing Docker Compose service; Spark/PySpark 4.3.0, Java 21, local `local[4]`, container limit 4 CPU / 8 GB RAM. Gold reads Silver Parquet only; no raw trip input is used.

### Gold contract and January pilot

Before the annual run, the datasets, grains, schemas, formulas, partition layout, and NULL/anomaly semantics were recorded in `docs/DATA_DICTIONARY.md`:

- `demand_by_time`: source year/month + pickup date/hour/weekday.
- `demand_by_pickup_zone`: same time keys + pickup zone ID/name/borough.
- `demand_by_dropoff_zone`: same pickup time keys + drop-off zone ID/name/borough; this counts destination zones of trips that started in that time bucket.
- `quality_summary`: source month + category/code; includes Silver accepted/rejected totals, reason codes, accepted anomaly flags, and NULL counts/rates for five optional columns in both Silver accepted and rejected.

January pilot results:

| Output | Rows | Parquet bytes |
|---|---:|---:|
| `demand_by_time` | 744 | 49,651 |
| `demand_by_pickup_zone` | 77,507 | 3,381,642 |
| `demand_by_dropoff_zone` | 116,056 | 4,620,183 |
| `quality_summary` | 19 | 14,566 |

Pilot input reconciled: **2,964,624 source = 2,963,736 accepted + 888 rejected**. Each of the three demand tables summed to 2,963,736 trips. The fresh Spark read matched output schemas, quality totals, reasons, flags, and accepted/rejected NULL counts. ETL elapsed **32.054 seconds**; validation elapsed **10.795 seconds**. PASS — `results/logs/phase3_gold_pilot_2024-01.log`, `phase3_gold_pilot_validation_2024-01.log`, `results/metrics/phase3_gold_etl_1months_gold.json`, and `phase3_gold_validation_1months_gold.json`.

### Full-year Gold run and output reread

All twelve months ran only after the January pilot passed. Full-year totals reconcile exactly with the Silver baseline:

`41,169,720 source = 41,155,786 accepted + 13,934 rejected`

| Gold dataset | Rows | Parquet bytes |
|---|---:|---:|
| `demand_by_time` | 8,783 | 597,910 |
| `demand_by_pickup_zone` | 1,061,640 | 44,815,056 |
| `demand_by_dropoff_zone` | 1,456,932 | 58,880,779 |
| `quality_summary` | 231 | 151,681 |
| **Total** | **2,527,586** | **104,445,426** |

- Full-year Gold ETL elapsed **281.361 seconds** (4 min 41.361 sec); monthly timings, exact row counts, schemas and bytes are in `results/metrics/phase3_gold_etl.json` and `gold_etl_2024-MM.json`.
- A separate Spark job reread all 12 Gold and Silver month partitions in **76.519 seconds**. **12/12 months PASS**, with all 10 checks per month: exact demand and quality schemas, each demand trip-count sum, accepted/rejected totals, rejection reason counts, anomaly flag counts, NULL counts and quality rate formulas. Evidence: `results/logs/phase3_gold_full_validation.log`, `results/metrics/phase3_gold_validation.json`.
- Each of the five optional fields had 4,089,638 NULLs in accepted and 1,594 in rejected Silver rows per year; no value was imputed. Anomaly-flagged accepted trips remain included in demand measures.
- Unit/regression suite: **9/9 PASS in 33.430 seconds**, including Gold grain/quality/null assertions and an injected mid-publish failure confirming all pre-existing monthly outputs are restored. Evidence: `results/logs/phase3_tests.log`.
- Outputs are month-partitioned at `data/gold/<dataset>/year=2024/month=MM/`. ETL stages all four monthly outputs before publishing; failure rollback was exercised by the unit test.

### Issues and limitations

- Docker Desktop and the existing Spark service were stopped at the start; starting the installed app and `docker compose up -d spark` resolved it. No software or system configuration was changed. Recovery evidence: `results/logs/phase3_environment_recovery.log`.
- Spark emitted its standard non-blocking native-Hadoop-library warning and used built-in Java classes; jobs and checks completed successfully.
- Spark is local single-machine execution, not cluster scaling. The elapsed times above are one pipeline run each, not a controlled benchmark.

## Not covered / remaining

Phase 5 dashboard checks and Phase 6 document checks are recorded below. Multi-node behavior is **NOT RUN**. All Phase 4 timings below are local single-machine observations; none is a distributed-scaling claim.

## Phase 4 — controlled experiments (complete)

The benchmark is implemented in `src/nyc_taxi/experiments.py` and invoked by `scripts/run_experiments.py`. It reads existing Silver accepted Parquet and applies the three Gold demand aggregations; acquisition, Silver ETL, Gold ETL and quality-summary aggregation are excluded. The scaling windows are fixed: January, January–March, January–June and January–December. The January format inputs are both generated from the same 17-column Gold-demand projection of Silver accepted. CSV uses the projected Parquet schema explicitly; schema inference is disabled. Format-input preparation is measured separately and excluded from the per-format workload timings.

The three repetitions for each workload and each format passed. Every scaling run reports source rows/bytes/file count, output rows/bytes/Parquet file count, stage timings, versions/configuration/resource limits and per-run cache notes. Format runs additionally check paired output schemas, row counts and summary measures. Temporary projected Parquet, CSV and aggregation outputs live under a unique ignored `data/benchmark_tmp/` run directory and are removed after final metrics are written. No Silver or Gold output was changed.

### Scaling experiment

Environment: Spark/PySpark 4.3.0, Python 3.10.12, Java 21.0.13; `local[4]`, driver memory 4g, 8 shuffle partitions, container cap 4 CPU / 8 GiB. One Spark/JVM session was reused for all repetitions per command. Spark startup was reported separately: 5.391 seconds. The scaling experiment suite took 760.726 seconds. Cache notes distinguish the Spark DataFrame cache (unpersisted between runs) from OS/page cache, which was uncontrolled and not flushed.

| Fixed workload | Silver input rows | Input Parquet bytes / files | Three-demand output rows | Output Parquet bytes / files | Median elapsed (min–max), sec |
|---|---:|---:|---:|---:|---:|
| 2024-01 | 2,963,736 | 78,713,258 / 4 | 194,307 | 8,051,476 / 11 | 18.229 (16.798–29.078) |
| 2024-01–03 | 9,551,920 | 252,514,104 / 12 | 590,278 | 23,522,293 / 10 | 33.058 (32.997–33.750) |
| 2024-01–06 | 20,325,766 | 537,753,253 / 24 | 1,227,206 | 48,088,165 / 11 | 71.395 (70.335–72.145) |
| 2024-01–12 | 41,155,786 | 1,091,910,157 / 51 | 2,527,355 | 96,917,481 / 12 | 118.400 (115.220–145.552) |

These are results for one local machine/runtime and this aggregation workload only; they do not establish distributed scaling or general Spark performance.

### January CSV vs projected Parquet

Both inputs contained 2,963,736 Silver rows and the same 17 columns. The input preparation (reading/counting source projection and writing both temporary formats) took 23.689 seconds total: projected Parquet write 7.149s and CSV write 6.734s. This preparation is excluded from the three paired measured runs. The original January accepted partition was 78,713,258 bytes across four files; the matched projection was 37,949,698 bytes in Parquet (four files) and 356,776,992 bytes in CSV (four files). CSV used an explicit schema, not inference.

| Input format | Median read (sec) | Median aggregation/write (sec) | Median measured run total (sec) | Output rows across 3 demand outputs | Output Parquet bytes / files |
|---|---:|---:|---:|---:|---:|
| Projected Parquet | 3.207 | 8.611 | 14.461 | 194,307 | 8,051,476 / 11 |
| CSV | 6.989 | 8.450 | 18.364 | 194,307 | 8,048,784 / 11 |

All three pairs passed row-count and aggregate-summary equality checks. Output Parquet byte counts are reported independently and are not an equality criterion. The format suite took 146.365 seconds including preparation and reported Spark startup separately at 5.239 seconds. This is a measurement of this local run and schema/workload only, not a general format-performance claim.

### Test results

The final regression suite passed **18/18 in 41.858 seconds**; see `results/logs/phase4_tests.log`. Tests cover fixed workload ranges, aggregate reconciliation, same-projection CSV/Parquet row and measure equality, required metrics fields, Spark/runtime metadata, unique rerun directories, and graceful resource/disk rejection. Primary outputs: `results/metrics/phase4_scaling_experiment.json`, `results/metrics/phase4_format_comparison.json`, `results/logs/phase4_scaling_experiment.log`, and `results/logs/phase4_format_comparison.log`.

### Failures, recovery, and superseded results

1. A scaling attempt failed during Spark boolean configuration lookup; that lookup was corrected. A later run produced nine measurements before the JVM ran out of heap at 12 months with `MEMORY_AND_DISK`. Partial evidence is retained in `phase4_scaling_attempt_1_failure.*`; changing input persistence to `DISK_ONLY` enabled the complete 12-run suite without changing container limits.
2. The first CSV attempt failed because Spark CSV cannot serialize the Silver array-valued `quality_flags`; only demand-required columns are now projected. A subsequent three-pair run produced equal outputs but compared CSV projection bytes to the full Silver Parquet bytes. That result is archived as `phase4_format_comparison_attempt_2_superseded.json` and corresponding log, status **SUPERSEDED**. The final comparison stages the same projection in both formats and passed all three pairs.
3. A missing `return` in the Spark configuration helper and an unreachable metrics validator were corrected. The final 18-test suite passes, and the final benchmark metrics include the captured runtime identifiers. Scaling elapsed/output observations were not altered when the static runtime identifiers were backfilled from a direct observation in the same running Spark container.

All final temporary benchmark directories were cleaned. Dashboard verification is recorded in Phase 5 below; Phase 6 artifact generation and remaining native-render verification are recorded in the following section.

## Phase 5 — Dashboard and runtime evidence

**Run date:** 2026-11-27

**Runtime:** Docker Compose dashboard service, Streamlit 1.52.2, DuckDB 1.4.3; local-only port `127.0.0.1:8501`; service limit 1 CPU / 2 GiB. It mounts verified `data/gold/` read-only. The existing Spark service remained running with its unchanged 4 CPU / 8 GiB limits. No raw or Silver paths are mounted by the dashboard.

### Implementation and real-data smoke check

The app validates all four Gold schemas before querying Parquet: `demand_by_time`, `demand_by_pickup_zone`, `demand_by_dropoff_zone`, and `quality_summary`. Demand KPIs use `demand_by_time` alone to avoid double counting. Month/date/borough filters are applied in DuckDB, and zone results are aggregated and limited to the top 20 before returning to Streamlit. Quality remains monthly grain; the UI preserves NULL counts, shows rates and denominators, and warns that reason codes/anomaly flags may overlap. Drop-off demand is described as grouped by pickup time bucket, not drop-off time.

Observed with the live app and real Gold data:

- All four schemas validated. Full-year accepted demand KPI: **41,155,786**.
- January demand query returned **2,963,736 accepted**; monthly quality showed **888 rejected**.
- January top pickup zone: **JFK Airport (145,185 trips)**.
- Month/date and borough/zone controls were exercised; the dashboard changed the displayed aggregates. A January selection with February-only dates showed the explicit empty state.
- The app returned HTTP 200 from its health endpoint after rebuilding the image. No ETL or benchmark was run.

### Test results and evidence

- Dashboard helper tests: **5/5 PASS** (Parquet contract fixtures, filters, quality denominator/overlap semantics, empty state, and actionable missing/invalid Gold errors), `results/logs/phase5_dashboard_tests.log`.
- Project regression command: **23 tests, 18 PASS, 5 SKIP**. The five dashboard cases are intentionally skipped in Spark because the service-specific DuckDB dependency is not installed there; they were run separately in the dashboard image. Evidence: `results/logs/phase5_regression_tests.log`.
- Actual app screenshots: `results/screenshots/phase5_dashboard_overview.png` and `results/screenshots/phase5_dashboard_quality.png`.
- Smoke query evidence: `results/logs/phase5_gold_dashboard_smoke.log`.

The browser emitted non-fatal Vega-Lite version/empty-extent warnings during filter reruns; HTTP health, Gold queries, visible values, and the empty state remained functional. These warnings do not indicate missing Gold data.

### Phase 6 — Report and presentation artifacts

**Generation date:** 2026-11-27.

Generated artifacts:

- Editable report: `reports/bao_cao_ky_thuat_sic_nyc_taxi.docx`; companion PDF: `reports/bao_cao_ky_thuat_sic_nyc_taxi.pdf` (13 pages).
- Editable presentation: `reports/presentation_sic_nyc_taxi.pptx` (15 slides); companion PDF: `reports/presentation_sic_nyc_taxi.pdf` (15 pages).
- Charts: `reports/figures/`; dashboard screenshots embedded from the actual Phase 5 evidence under `results/screenshots/`.
- Structural/content evidence: `reports/phase6_artifact_validation.json`; selected claim comparison across DOCX/PDF: `reports/phase6_cross_format_check.log`; visual PDF inspection: `reports/phase6_visual_qa.log`.

The generator reads the saved Phase 2–4 metrics JSON and Phase 5 screenshots. Structural validation passed (DOCX: 156 paragraphs, 8 tables, 6 images; PPTX: 15 slides, 6 images, all shapes within slide bounds). Selected verified totals, benchmark scope, Gold pickup-time grain and license caveat were checked across the editable report and PDF. Earlier montage QA was performed on the PDFs before the WPS exports replaced them.

**WPS review: SAMPLE ONLY for the report; PASS for the presentation slides.** WPS opened the 13-page DOCX. The cover, early pages and source-scope table break were viewed. The table's first row was configured to repeat and the repeated header was visible in the WPS-exported report PDF on page 5. All 15 PPTX slides were reviewed in WPS with no visible clipping.

Both PDFs were exported from their editable source documents using WPS Microsoft Print to PDF. WPS showed 13/13 pages for the report and 15/15 for the presentation. Current exported PDF samples checked: report pages 1, 4, 5 and 13; presentation pages 1 and 15. No clipping was observed in inspected views. Full page-by-page DOCX review and full visual review of the current WPS-exported PDFs are **NOT RUN**; Phase 6 remains incomplete.

No ETL, dashboard, or Phase 4 benchmark was rerun, and no Phase 1–5 data/metrics were changed for document generation. Spark and experiment results remain local single-machine observations; no distributed-scaling claim is made.

### Remaining scope

Phase 5 dashboard implementation and live verification remain complete. Phase 6 artifacts exist, presentation slides were reviewed and PDFs exported in WPS, but the report and current PDF exports still need full page-by-page review. Multi-node testing is **NOT RUN**. The dashboard does not read raw/trip-level rows.
