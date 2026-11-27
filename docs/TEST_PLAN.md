# Test Plan

## Phase 1 — acquisition and source profile

Inputs are the officially published TLC 2024 monthly Parquet files and taxi-zone lookup in `data/raw/tlc_yellow_2024/`. Tests operate on acquired files and generated metadata, not fabricated fixtures.

| ID | Objective | Preconditions / command | Expected result | Actual result | Status / evidence |
|---|---|---|---|---|---|
| SRC-01 | Confirm full selected source scope | Run `scripts/acquire_data.py`; inspect manifest | 12 distinct months and one lookup file are present | 12 months + 1 lookup recorded | PASS; test log |
| SRC-02 | Verify downloaded file integrity | `docker compose exec spark python3 -m unittest discover -s /workspace/tests -v` | Each raw file exists; byte size and SHA-256 match manifest | All 13 files matched | PASS; test log |
| SRC-03 | Confirm monthly trip count/schema coverage | Inspect Spark-generated source profile | Each month readable, positive rows, totals reconcile | 41,169,720 rows; 12 files profiled | PASS; profile JSON |
| SRC-04 | Detect schema drift in selected year | Compare physical name/type pairs for each month | One 19-column schema; required fields present; 2025 fee absent | One schema; expected required fields; no `cbd_congestion_fee` | PASS; profile JSON and test log |
| SRC-05 | Verify lookup readability | Read CSV through Spark | 265 rows and four fields | 265 rows, four fields | PASS; profile JSON and test log |

Run the tests from PowerShell at the repository root:

```powershell
docker compose exec spark python3 -m unittest discover -s /workspace/tests -v
```

## Phase 2 — Silver data cleaning

The rules are defined in `DATA_DICTIONARY.md` and implemented in `src/nyc_taxi/silver_etl.py`.

| ID | Objective | Input / command | Expected result | Actual result | Status / evidence |
|---|---|---|---|---|---|
| SIL-01 | Verify required-column/type contract and reason/flag logic | `python3 -m unittest discover -s /workspace/tests -v` | Invalid schema fails explicitly; valid, invalid-time, missing-time, out-of-month, and anomalous records get the specified codes | 2 Silver unit tests passed; all 7 project tests passed | PASS; `results/logs/phase2_tests.log` |
| SIL-02 | Reconcile real January rows | `python3 /workspace/scripts/run_silver_etl.py --month 1` | Source rows equal accepted plus quarantined; reject reasons are counted | 2,964,624 = 2,963,736 + 888; 870 nonpositive-duration and 18 out-of-month reasons | PASS; `results/metrics/silver_etl_2024-01.json`, pilot log |
| SIL-03 | Check duplicate and optional-NULL handling | Same January pilot | Exact duplicates reported; optional NULLs preserved and before/after rates recorded | 0 exact duplicates; 140,162 NULLs before and 140,051 among accepted for each of five nullable optional fields | PASS; January metrics |
| SIL-04 | Check zone lookup and output schema | Same January pilot | Unique lookup keys; accepted zone names mapped; typed Silver schemas saved | 265 lookup rows; 0 accepted rows without either zone name; accepted/rejected schemas recorded | PASS; January metrics |
| SIL-05 | Verify month rerun does not append duplicate rows | Run the same monthly command twice and replace the existing January partition | Stable accepted/rejected counts; no stale staging/backup directories | Repeated January runs each wrote 2,963,736 accepted and 888 rejected; the final run replaced the real January partition. Isolated staging target had no leftover staging/backup paths. | PASS for overwrite/rerun counts; exact full-row comparison **NOT VERIFIED** because its comparison action ran out of Java heap; `results/metrics/phase2_january_rerun_validation.json` and related logs |
| SIL-06 | Process all twelve months after pilot | `python3 /workspace/scripts/run_silver_etl.py --all` | Every month reconciles, writes accepted/rejected Parquet and metrics | 41,169,720 source = 41,155,786 accepted + 13,934 rejected; all monthly reconciliations passed; 4 exact duplicate copies retained in quarantine | PASS; `results/logs/phase2_full_etl.log`, `results/metrics/phase2_silver_etl.json` |
| SIL-07 | Reread all written Silver Parquet and validate outputs | Spark reads all `month=*/accepted` and `month=*/rejected` output | Output counts/schema reconcile; accepted rows have valid duration/month/zone mapping; rejects have reasons | 41,155,786 accepted and 13,934 rejected reread; 0 accepted with missing zone names, nonpositive duration, or pickup/source-month mismatch; 0 rejected without reasons | PASS; `results/logs/phase2_silver_validation.log`, `results/metrics/phase2_silver_validation.json` |

For the full year, each of `passenger_count`, `RatecodeID`, `store_and_fwd_flag`, `congestion_surcharge`, and `Airport_fee` had 4,091,232 NULLs before cleaning (9.9375%) and 4,089,638 NULLs among accepted rows (9.9370%). Missing optional values were not imputed. Negative fare/total, zero distance, distance over 100 miles, and duration over 24 hours are retained with flags rather than treated as proof of invalidity. The January pilot NULL rates were 4.7278% before and 4.7255% after.

## Phase 3 — Gold analytics

The Gold contract is documented in `DATA_DICTIONARY.md`. The ETL consumes Silver accepted/rejected only; validation rereads Gold Parquet and Silver with Spark.

| ID | Objective | Input / command | Expected result | Actual result | Status / evidence |
|---|---|---|---|---|---|
| GOLD-01 | Verify demand grain/measures, quality categories, NULL counts/rates, and safe rollback on failed publish | `docker compose exec spark python3 -m unittest discover -s /workspace/tests -v` | Demand groups/formulas reconcile; optional NULLs are not imputed; a failed multi-dataset publish restores all previous monthly outputs | Full suite **9/9 PASS in 33.430 sec**; Gold tests covered NULL summaries and injected failure preserving all four existing outputs | PASS; `results/logs/phase3_tests.log` |
| GOLD-02 | Pilot Gold on January before annual run | `docker compose exec spark python3 /workspace/scripts/run_gold_etl.py --month 1`, then `validate_gold.py --month 1` | Read Silver only; publish four schemas; each demand trip-count sum and quality count reconciles with Silver | 2,963,736 accepted + 888 rejected; 744 time, 77,507 pickup-zone, 116,056 drop-off-zone and 19 quality rows. ETL 32.054 sec; validation 10.795 sec; all checks PASS | PASS; `results/logs/phase3_gold_pilot_2024-01.log`, `phase3_gold_pilot_validation_2024-01.log`, `results/metrics/phase3_gold_etl_1months_gold.json` |
| GOLD-03 | Run Gold over all twelve months after pilot passes | `docker compose exec spark python3 /workspace/scripts/run_gold_etl.py --all` | Source counts equal Silver; monthly outputs are rerunnable Parquet and output metrics record schemas, rows, bytes and elapsed time | 41,155,786 accepted, 13,934 rejected; 2,527,586 total Gold rows (8,783 time; 1,061,640 pickup-zone; 1,456,932 drop-off-zone; 231 quality); 104,445,426 Parquet bytes; 281.361 sec ETL elapsed | PASS; `results/logs/phase3_gold_full_etl.log`, `results/metrics/phase3_gold_etl.json` |
| GOLD-04 | Reread all Gold month partitions with Spark and reconcile against Silver | `docker compose exec spark python3 /workspace/scripts/validate_gold.py --all` | All 12 months satisfy exact schemas, demand counts, accepted/rejected totals, reason/flag/NULL counts and quality rate formulas | **12/12 months PASS**, all 10 checks per month; 76.519 sec elapsed | PASS; `results/logs/phase3_gold_full_validation.log`, `results/metrics/phase3_gold_validation.json` |

Gold partitions use `data/gold/<dataset>/year=2024/month=MM/`. The month-by-month ETL time (281.361 seconds for this run) is a single local pipeline execution, **not** a controlled scaling benchmark.

## Phase 5 — Dashboard

The dashboard is a separate Streamlit/DuckDB service. It reads only the four verified Gold Parquet datasets; the Gold mount is read-only. Dashboard helper tests run in its dependency image, while the project regression suite runs in Spark.

| ID | Objective | Command / evidence | Actual result | Status |
|---|---|---|---|---|
| DASH-01 | Validate all four Gold schemas and required partition columns; actionable missing/invalid data errors | `docker compose exec -T dashboard python -m unittest discover -s /app/tests -p test_dashboard_data.py -v` | **5/5 PASS**: schema validation, month/date/borough filtering, quality denominators and overlap, empty/invalid selections, and missing/invalid Gold errors | PASS |
| DASH-02 | Run the application and query real Gold Parquet | `http://localhost:8501`, dashboard smoke log | Health endpoint HTTP 200; all four schemas validated; full-year accepted KPI 41,155,786. January returned 2,963,736 accepted / 888 rejected; top pickup zone JFK Airport, 145,185 trips | PASS |
| DASH-03 | Check user-visible filters and empty state | Live app, month/date/zone/borough filters | January and Queens/drop-off selections changed displayed aggregates; January with February date range displayed the explicit no-demand empty state | PASS |
| DASH-04 | Regression tests and runtime isolation | `docker compose exec spark python3 -m unittest discover -s /workspace/tests -v` | 23 tests: **18 PASS, 5 SKIP** (dashboard-specific tests run in DASH-01 because DuckDB is not installed in Spark). Dashboard HTTP 200; Spark container remained running | PASS |
| DASH-05 | Save actual application screenshots | `results/screenshots/` | Overview and quality screenshots were captured from the running app with real Gold data | PASS |

Evidence: `results/logs/phase5_dashboard_tests.log`, `phase5_regression_tests.log`, `phase5_gold_dashboard_smoke.log`, `results/screenshots/phase5_dashboard_overview.png`, and `phase5_dashboard_quality.png`.

## Phase 6 — Report and presentation

| ID | Objective | Command / evidence | Actual result | Status |
|---|---|---|---|---|
| DOC-01 | Generate editable Vietnamese report and PDF using saved, verified project evidence | `reports/build_deliverables.py`; `reports/phase6_artifact_validation.json` | DOCX: 156 paragraphs, 8 tables, 6 images. Companion PDF: 13 pages; key verified counts, local single-machine scope, pickup-time grain, and license caveat present in both formats | PASS |
| DOC-02 | Generate editable 10–15 slide deck and PDF | `reports/presentation_sic_nyc_taxi.pptx`, `reports/presentation_sic_nyc_taxi.pdf`, artifact validation JSON | 15 slides and 6 images; all shapes within slide bounds; PDF has 15 pages | PASS |
| DOC-03 | Visually inspect rendered PDF pages and compare report claims across DOCX/PDF | WPS-exported PDFs; `reports/phase6_cross_format_check.log` | Current report PDF sampled at pages 1, 4, 5 and 13 (13/13 pages); presentation PDF sampled at pages 1 and 15 (15/15 pages). All 15 editable slides were reviewed in WPS. Repeated source-table header is visible on report page 5; no clipping observed in inspected views. Prior montage review applied to the replaced PDFs | **SAMPLE ONLY** for current PDFs |
| DOC-04 | Native WPS rendering and export-equivalence check | Open and export DOCX/PPTX in WPS Office | DOCX opened; first-row repeat-header formatting was enabled and confirmed in the WPS-exported PDF. PPTX opened and all 15 slides reviewed. Both PDFs exported with Microsoft Print to PDF. Full DOCX page-by-page review and all-page PDF comparison remain NOT RUN | **SAMPLE ONLY** |

Phase 6 is **not complete** until the full DOCX and current WPS-exported PDFs receive page-by-page visual review. All 15 PPTX slides were reviewed in WPS. The deliverables use only saved Phase 2–4 metrics and actual Phase 5 screenshots; no data pipeline, dashboard, or benchmark was rerun for document generation. Spark/benchmark evidence remains local single-machine, not cluster scaling.

## Later phase tests

Multi-node behavior is **NOT RUN**. Silver/Gold full-year elapsed times and Phase 4 benchmark results remain local single-machine observations, not cluster-scaling claims.

## Phase 4 — controlled experiments

The benchmark script reads the existing Silver accepted Parquet and applies the same three Gold demand aggregations; it excludes source acquisition, Silver ETL and Gold ETL. Scaling windows are fixed at January, January–March, January–June and January–December. For January format comparison, projected Parquet and CSV are both created from the same demand-column projection of Silver accepted; CSV uses the explicit projected-Parquet schema (inference disabled). Format-input preparation and Spark session startup are reported separately from measured runs. Three repetitions are requested by default. Each run unpersists its Spark input; OS page cache is not controlled or flushed.

| ID | Objective | Command / expected evidence | Actual result | Status |
|---|---|---|---|---|
| EXP-01 | Regression/unit suite including workload selection, aggregate reconciliation, CSV/Parquet aggregate equality, metrics contract, unique temp output, disk/resource rejection | `docker compose exec spark python3 -m unittest discover -s /workspace/tests -v` | **18/18 PASS in 41.858 sec**; `results/logs/phase4_tests.log` | PASS |
| EXP-02 | Four fixed Silver scaling workloads, three repetitions each | `docker compose exec spark python3 /workspace/scripts/run_experiments.py --scaling --repetitions 3` | **PASS**, 12 measured runs; medians (min–max): 1 month 18.229s (16.798–29.078), 3 months 33.058s (32.997–33.750), 6 months 71.395s (70.335–72.145), 12 months 118.400s (115.220–145.552). All three Gold-equivalent outputs reconcile on each run. Full row/byte/file metrics: `results/metrics/phase4_scaling_experiment.json`; log: `results/logs/phase4_scaling_experiment.log`. | PASS |
| EXP-03 | Compare January Silver CSV vs projected Parquet with the same aggregation/schema, three paired repetitions and output equality | `docker compose exec spark python3 /workspace/scripts/run_experiments.py --format-comparison --repetitions 3` | **PASS**, 3 pairs / 6 runs; each input has 2,963,736 rows and the same 17 demand columns. Input: projected Parquet 37,949,698 bytes / 4 files; CSV 356,776,992 bytes / 4 files. Median read: 3.207s Parquet, 6.989s CSV; median aggregation-write: 8.611s, 8.450s; median measured run total: 14.461s, 18.364s. All output rows and summary measures matched; output totals: 194,307 rows and 8,051,476 Parquet bytes (projected-Parquet input run), 194,307 rows and 8,048,784 bytes (CSV input run), 11 files each. CSV schema is explicit; inference disabled. Metrics: `results/metrics/phase4_format_comparison.json`; log: `results/logs/phase4_format_comparison.log`. | PASS |

If fewer than three repetitions are explicitly requested, the result must be labeled **SAMPLE ONLY**, not PASS. A run's first/subsequent cache condition describes Spark cache state only; operating-system cache remains uncontrolled. All benchmark results are local single-machine observations.

The scaling suite took 760.726 seconds and reported Spark session startup separately (5.391 seconds). The format suite took 146.365 seconds, including the separately recorded 23.689-second common-input preparation, and reported session startup separately (5.239 seconds). One Spark/JVM session was reused per invocation. Both runs used Spark/PySpark 4.3.0, Python 3.10.12, Java 21.0.13, `local[4]`, 4 CPU / 8 GiB container limits, and 8 shuffle partitions. OS/page cache was uncontrolled; no distributed-scaling claim is made.

An earlier format run that used full Silver Parquet versus projected CSV is archived as **SUPERSEDED**, because its input bytes/columns were asymmetric. The final comparison above uses matching projections. A first CSV attempt also failed on the unsupported array field; the demand projection removes that irrelevant field. Failure evidence is retained in the attempt-specific metrics and logs.
