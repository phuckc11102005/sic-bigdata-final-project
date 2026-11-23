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

## Later phase tests

Gold aggregate reconciliation, 1/3/6-month performance runs, CSV/Parquet format comparison, and dashboard smoke checks are **NOT RUN**. The all-12-month Silver processing time is not a scaling benchmark; it is one full pipeline run.
