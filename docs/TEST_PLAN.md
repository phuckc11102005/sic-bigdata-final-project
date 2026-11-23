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

## Later phase tests

Silver/reject row reconciliation, reason-code accuracy, null/range/duplicate checks, zone join coverage, rerun idempotency, Gold aggregate reconciliation, 1/3/6/12-month performance runs, format comparison, and dashboard smoke checks are **NOT RUN**. Add specific IDs and evidence before claiming those phases pass.
