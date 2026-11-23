# Big Data SIC Project Options — Phase 0

**Status:** Candidate A approved; final scope selected by the user delegation on 2026-11-23.
**Review date:** 2026-11-23. Dataset terms and links were checked on this date and must be recorded again at actual download.

## Scoring method

Scores are 1 (weak) to 5 (strong). Weighted score: relevance 15%, Big Data justification 20%, dataset access/terms 15%, fit to this machine 15%, SIC learning value 15%, experimentability 10%, demo value 10%. A higher feasibility score means lower setup and resource burden. Score estimates are comparative judgments, not measured results.

| Candidate | Relevance | Big Data | Data terms/access | Hardware fit | SIC fit | Experiments | Demo | Weighted |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| **A. NYC taxi trip demand and service patterns** | 5 | 5 | 4 | 4 | 5 | 5 | 5 | **4.70** |
| B. Long-term weather extremes from NOAA GHCN-Daily | 4 | 5 | 5 | 4 | 5 | 5 | 4 | 4.60 |
| C. Wikimedia pageview traffic trends and anomaly windows | 4 | 5 | 4 | 3 | 4 | 5 | 4 | 4.15 |
| D. Amazon product-review quality/sentiment analytics | 5 | 5 | 2 | 3 | 4 | 4 | 5 | 4.00 |
| E. Brazilian Olist commerce warehouse and delivery analytics | 5 | 2 | 3 | 5 | 4 | 4 | 5 | 3.85 |

## Candidate details

### A. NYC taxi trip demand and service patterns — recommended

- **Question:** How do trip volumes, duration, fares and demand by taxi zone vary by hour, weekday and month, and where do data-quality anomalies or unusual demand spikes appear?
- **Dataset:** Final scope is all 12 official 2024 Yellow Taxi monthly Parquet files plus the TLC taxi-zone lookup. The current TLC page lists all months for 2024; that year also predates the `cbd_congestion_fee` field added from 2025 onward.
- **Access/terms:** Files are downloadable from the [official TLC page](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page). The data registry points to [NYC.gov Terms of Use](https://www.nyc.gov/main/terms-of-use); no separate license for the direct TLC Parquet downloads was confirmed. Cite TLC, do not redistribute raw files, and note that TLC does not guarantee trip-record accuracy. See the [Yellow Taxi field dictionary](https://www.nyc.gov/assets/tlc/downloads/pdf/data_dictionary_trip_records_yellow.pdf).
- **Big Data case:** High-volume trip records accumulate over monthly releases; data has time, location, fare, distance, payment and vehicle-type dimensions. Columnar storage, partition pruning and distributed-style Spark transformations are educationally justified. The available PC will run Spark locally, not a multi-node cluster; evaluate larger subsets and storage/query choices honestly.
- **Methods/outputs:** Data validation; hourly/zone aggregates; transparent spike flags; compare CSV/Parquet on one month and Spark workloads at 1/3/6/12 months; dashboard maps and time filters. No ML is required.
- **Risks/effort:** Monthly schema differences, invalid/outlier trips, taxi-zone mapping and download volume. Process one month at a time and measure before adding older years.
- **Originality:** Different from the supplied e-commerce and cybersecurity examples.

### B. Long-term climate observations and extreme-weather patterns (NOAA GHCN-Daily)

- **Question:** How do daily temperature and precipitation patterns change across selected stations/regions and decades, and which stations show extreme or missing-data patterns?
- **Dataset/terms:** NOAA GHCN-Daily contains station-based daily observations in CSV across global land areas; files are organized by year and the feed is updated daily. NOAA’s AWS listing specifies CC0-1.0 and requests attribution for unaltered data. See [NOAA GHCN-Daily on AWS Open Data](https://registry.opendata.aws/noaa-ghcn/).
- **Big Data case/fit:** Long time span, many stations and heterogeneous observation elements; easy to scale by year/region. Hardware fit is good for subsets, though the annual text files mean careful filtering and typing are needed.
- **Methods/demo:** Quality-code filtering, missingness analysis, station/year aggregates, anomaly percentiles and interactive time/region chart. Risk: climatological claims require careful handling of station changes, quality flags and nonuniform coverage.

### C. Wikimedia pageview traffic and anomaly windows

- **Question:** How do pageview volumes change across projects/pages and time, and which unusual traffic periods merit investigation?
- **Dataset/terms:** Wikimedia publishes pageview analytics/data dumps; exact reuse terms and retention policy should be checked for the selected dump/API version before approval. Official starting point: [Wikimedia Analytics documentation](https://doc.wikimedia.org/analytics/).
- **Big Data case/fit:** Large, time-indexed event aggregates with high cardinality and recurring daily/hourly files; Spark group-by/window work is natural. Feasibility is medium because choosing and downloading a bounded slice takes care.
- **Methods/demo:** Hourly/daily trends, seasonal baselines, robust z-score or median absolute deviation anomaly flags, and page/project filters. Risk: bot traffic, page renames and high-cardinality queries can complicate interpretation.

### D. Amazon product-review quality and sentiment analytics

- **Question:** How do ratings/text change by product/category over time, and can review text indicate product-quality spikes?
- **Dataset/terms:** Amazon Reviews 2023 is available from [McAuley Lab on Hugging Face](https://huggingface.co/datasets/McAuley-Lab/Amazon-Reviews-2023). The dataset publisher says it is not in a position to assign a license to the dataset and describes research-purpose availability; this is a material reuse uncertainty, not a clean open license. Verify terms and ethical/privacy constraints before selection.
- **Big Data case/fit:** Tens of millions/billions of text records and high variety; PySpark text ETL and Parquet are appropriate but the full source is unsuitable for an unmeasured first run on 16 GB RAM.
- **Methods/demo:** Aggregate ratings and review counts; optional lightweight sentiment baseline; product/category trend dashboard. Risk: licensing, text-language quality, category bias, and training cost. Also overlaps two supplied examples.

### E. Brazilian Olist commerce warehouse and delivery analytics

- **Question:** Which order, seller, geography and delivery factors relate to late delivery and customer review scores?
- **Dataset/terms:** Brazilian E-Commerce Public Dataset by Olist on [Kaggle](https://www.kaggle.com/datasets/olistbr/brazilian-ecommerce); check the current dataset card and license terms before downloading. Common listings identify CC BY-NC-SA 4.0, which restricts commercial use and requires share-alike for derivatives; verify against the source page.
- **Big Data case/fit:** Rich multi-table variety and joins, but the dataset is about 100K orders and is not intrinsically large enough to justify cluster performance claims. It fits the machine and is strong for warehouse/schema learning; a scalable synthetic/replication benchmark would need transparent labeling.
- **Methods/demo:** Multi-table ETL, fact/dimension tables, on-time delivery and review aggregates, BI dashboard. Risk: already present in a supplied report and limited volume.

## Recommendation

Recommend **Candidate A: NYC taxi trip demand and service patterns**. It has the strongest combination of a distinct subject, official repeatable data source, spatial/time variety, a measurable data-engineering comparison, and a convincing dashboard. The question remains useful without introducing an ML model or an oversized stack.

The Big Data claim will be qualified: the project will implement a Spark pipeline that can process many months of public trip records, but the user's current PC only supports local execution. The project can test scaling behavior across input sizes and partition/format configurations; it will not claim cluster-level horizontal scaling unless a genuine multi-node environment is later approved and run.

**Decision:** Candidate A is approved. Final scope is all 12 monthly 2024 Yellow Taxi files plus the official taxi-zone lookup. Acquisition/profile results are now recorded in `DATASET_CARD.md` and `data/metadata/`; ETL quality and processing metrics remain unmeasured until those phases run.
