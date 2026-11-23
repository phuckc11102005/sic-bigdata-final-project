# Project Progress

**Current phase:** Phase 1 — source acquisition and environment verification complete; phase 2 data-quality contract is next.
**Updated:** 2026-11-23.

## Completed before this implementation turn

- Read master instructions; surveyed workspace, hardware and tools.
- Reviewed the accessible project reference artifacts and clearly marked PDF materials that could not be reviewed.
- Compared five topics; NYC Yellow Taxi 2024 and the initial architecture were approved.
- Installed Docker Desktop/WSL in the previous setup work and prepared the Spark Compose service.
- Finalized proposal, architecture, data flow, logical dictionary, technology stack and dataset card.

## Completed in Phase 1

- Rechecked OS/resources and actual runtime. Docker Desktop had been stopped; started the existing installation and started the Compose service. Verified Java 21.0.13, Python 3.10.12, Spark/PySpark 4.3.0.
- Created a reproducible TLC acquisition script. Downloaded all 12 Yellow Taxi 2024 monthly Parquet files and official zone lookup. Recorded official URLs, UTC acquisition times, HTTP statuses, byte sizes and SHA-256 hashes.
- Spark `local[4]` verified every file checksum and profiled all source files. Twelve trip files have one consistent 19-column physical schema.
- Observed 41,169,720 taxi rows in 693,001,713 trip-file bytes. Lookup has 265 rows and 4 columns (12,331 bytes).
- Added five source acquisition/profile regression tests; all five passed, including recomputing all 13 SHA-256 values.
- Updated the Vietnamese-facing README, implementation plan, environment report, dataset card, data dictionary, architecture and progress documents.
- Added `.gitignore` rules for raw/reference data, local config, credentials and generated ETL outputs.

## Current artifacts

- `scripts/acquire_data.py`
- `src/nyc_taxi/profile_sources.py`
- `tests/test_source_profile.py`
- `data/metadata/acquisition_manifest.json`
- `data/metadata/observed_source_profile.json`
- `results/logs/phase1_tests.log`
- `docs/IMPLEMENTATION_PLAN.md`
- `README.md`

Raw source files are present locally under `data/raw/tlc_yellow_2024/` and excluded from Git.

## Tests and evidence

- Acquisition: 13 direct TLC source files downloaded; HTTP 200; manifest saved.
- Spark profiling: PASS — 12 monthly Parquet files and lookup opened; 41,169,720 trip rows counted; identical monthly schema observed.
- `python3 -m unittest discover -s /workspace/tests -v`: **PASS, 5/5 tests**, log at `results/logs/phase1_tests.log`.
- Silver/Gold pipeline, business quality rules, benchmark, dashboard and report: **NOT RUN**.

## Git and GitHub

- Local Git repository initialized for this milestone after staged-scope, secret-pattern and large-file checks; references/raw files remain excluded.
- GitHub remote/repository: none. No push performed. Before any GitHub creation, check auth/status and inspect target; request separate approval for destination/visibility as instructed in the master brief.
- Latest commit: none.

## Blockers and next actions

- No blocker to continue implementation. The TLC page does not confirm a separate license for direct Parquet downloads; raw files stay local and excluded from distribution.
- Next phase: define explicit quality rules and reason codes using the acquired physical schema; run a month-level validation prototype; verify reject retention and count reconciliation before scaling to all 12 months.
- The reference-review document still lists sample PDFs that were not reviewable with available tools. This does not block the original project.
- All performance claims remain **NOT RUN**; execution is local single-machine Spark, not a multi-node cluster.
