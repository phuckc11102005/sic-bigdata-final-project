# Reference Review — Phase 0

**Review date:** 2026-11-23
**Method:** Inspected all five extracted reference folders, listed nested ZIP contents, read available DOCX text and Python/Notebook artifacts, and retried PDF review after the environment update. No dedicated PDF text utility is installed. A temporary experimental parser recovered text from `BaoCao.pdf`, `Report_TranTuanAnh.pdf`, `Code_TranTuanAnh.pdf`, and `Slide_TranTuanAnh.pdf`; font/stream handling is imperfect and does not replace visual inspection. Other PDFs listed below remain **NOT REVIEWED**. Report outcome numbers are claims in the supplied samples, not independently reproduced results.

## 1. Recommendation-system sample

**Available files:** `Report_TranTuanAnh.pdf`, `Slide_TranTuanAnh.pdf`, `Code_TranTuanAnh.pdf`.

- **Project title/problem evidenced by report:** A movie recommendation system using a Big Data pipeline and web application.
- **Dataset/method:** The report describes GroupLens `ml-latest-small`: 610 users, about 9,000 movies and 100,836 ratings. It uses Spark MLlib ALS, with an 80/20 train/test split and a global-mean baseline. The report states one split produced RMSE 0.8890 for ALS versus 1.0485 for the baseline (about 15.2% lower RMSE).
- **Technologies and roles described:** NiFi ingestion, HDFS Bronze/Silver/Gold locations, Spark 3.5.1 for cleanup/ALS and Parquet, Hive for recommendation queries, Power BI for aggregate visualization, and Flask/SQLite for end-user functionality. The report states pipeline inputs were 3.15 MB and describes single-machine Ubuntu VM execution; it does not demonstrate a multi-node cluster.
- **Presentation/code evidence:** Extracted text from the report, code appendix and slides describes the architecture, SQL/Spark snippets, a recommendation web app, and a demo. Slide text reports Spark UI jobs and an example Top-10 result. The original figures/screenshots were not visually inspected.
- **Strengths to learn from:** Connects an ETL/modeling/serving pipeline to an end-user workflow; gives an explicit baseline and dataset size; includes limitations.
- **Limitations stated or visible:** The report notes one train/test split, reliance on RMSE alone, and no ranking metric or cross-validation; the dataset is small for a Big Data scale claim. A displayed example predicted rating exceeds the 0.5–5.0 scale, which the report notes should be clipped or handled. Treat this as an evaluation lesson.
- **Evidence paths:** `Report_TranTuanAnh.pdf` pages 17, 22, 26 in extracted page order for abstract/data/results/limitations; code appendix PDF pages 3–7; slide PDF pages 9–14 for scope, evaluation and claimed results. Page references are PDF page numbers; extracted text has encoding artifacts.

## 2. E-commerce analytics sample

**Available files:** `BaoCao.pdf`, `slide.pdf`, and `ecommerce-review-analytics-main.zip`.

- **Report PDF:** Text was extracted and reviewed. The title is “Xây dựng hệ thống đánh giá tâm lý người dùng và phát hiện xu hướng bất thường trên dữ liệu thương mại điện tử.” The report describes Amazon Reviews 2023 `All_Beauty` and `Amazon_Fashion`, a reported combined scope of about 2.87 million reviews, and a Bronze/Silver/Gold flow using object storage, Spark, dbt/DuckDB and Streamlit.
- **Methods and experiments described in report:** sentiment classification with class weighting and stratified resampling, including TF-IDF/linear models and n-gram variants; temporal/category/product aggregates; and product complaint-spike flags using a Z-score-style threshold. A results table reports an SVM bigram/class-weighted result of 83.66% accuracy and 84.35% weighted F1. The report also states dashboard/data-mart timings. These are sample claims and were not rerun. The report discusses class imbalance and weaker performance on minority/neutral classes.
- **Slide PDF:** **NOT REVIEWED**; experimental text extraction produced no usable text. Figures/screenshots were not visually reviewed.
- **Project identity evidenced by source:** The nested archive contains a review-analytics pipeline organized around Amazon Reviews 2023 categories `All_Beauty` and `Amazon_Fashion` (`scripts/ingest_data.py`). The ingestion code reads review and metadata splits from Hugging Face and uploads compressed JSONL to MinIO/S3 bronze paths.
- **Technologies evidenced by files:** PySpark preprocessing and sentiment model scripts; MinIO/S3-style storage; dbt models; DuckDB marts; Streamlit dashboard; Docker Compose defines MinIO and Spark master/worker services. These are roles visible in source, not proof that the full stack ran successfully.
- **Analytics evidenced by source:** text normalization, rating-derived sentiment labels, classification scripts (including TF-IDF/linear models), batch inference, monthly category metrics, product summaries, and negative-review spike alerts. The dashboard reads DuckDB marts for trends, products, and alerts.
- **Presentation/evaluation:** The report text is now readable, but the slide is not. The source archive includes an exploratory notebook and multiple model scripts; no run output was independently verified here.
- **Strengths to learn from:** End-to-end design links ingestion, transformations, model outputs, analytics marts, and a dashboard. It has explicit staging/model directories.
- **Limitations visible in supplied artifacts:** Top-level `README.md` is empty; the `dbt` README remains a starter template. The source archive includes a `.env.example` and a Compose file, so secret handling and safe configuration deserve careful review before any reuse. This project is already very close to one of the other Amazon-review examples and should not be copied.
- **Evidence paths:** nested archive `scripts/ingest_data.py`, `spark/preprocessing/review_pre.py`, `spark/nlp/`, `dbt_ecommerce/models/`, `streamlit/app.py`, `docker-compose.yaml`.

## 3. Beauty-review sample

**Available files:** `Amazon_Beauty_Big_Data_Project.ipynb`, the supplied Amazon Beauty report PDF, and its slide PDF.

- **Report and slide contents:** **NOT REVIEWED**. The report PDF and slide PDF remain inaccessible with the available reader; the experimental parser did not complete reliably on the report and produced no usable slide text.
- **Project/problem evidenced by the Notebook name and code:** Analysis of Amazon Beauty product reviews using the Amazon Reviews 2023 `All_Beauty` JSONL source.
- **Data and processing evidenced by code:** The Notebook retrieves records from Hugging Face, explores review fields including rating/text/timestamp/product and reviewer identifiers, and shows sample ingestion paths for 1,000 and 5,000 records. It writes CSV examples, reads them with PySpark, casts fields, checks nulls/ratings/duplicates, cleans text, derives time features, stores Parquet, and includes sentiment-analysis cells.
- **Technology roles evidenced:** Google Colab, Python/Pandas for sample exploration, PySpark configured with `.master("local[*]")`, Hugging Face datasets/API, CSV and Parquet.
- **Evaluation evidence:** The Notebook contains analysis and checks in cells, but no execution output was present in the file content as reviewed. It does not establish that the code ran or that a multi-node cluster was used. The demonstrated scopes named in code are samples (1,000 / 5,000), so any scalability conclusion would need separate evidence.
- **Strengths to learn from:** A clear, reproducible sequence from raw JSONL through typed/cleaned data, quality checks, and analytical output.
- **Limitations to account for:** Small sample-based cells do not by themselves demonstrate Big Data scale or distributed execution. The upstream dataset publisher states that it does not assign a license to the dataset; legal/ethical use must be evaluated before choosing it.
- **Evidence paths:** `Amazon_Beauty_Big_Data_Project.ipynb` cells for data retrieval, validation, PySpark transformations, Parquet output, and sentiment analysis.

## 4. Brazilian e-commerce sample

**Available files:** `Báo cáo Project Big Data.docx`, `etl_olist.py`, and `slide báo cáo.pdf`.

- **Slide contents:** **NOT REVIEWED**. The report DOCX was readable, but the PDF slide deck did not yield usable extracted text and was not visually rendered.
- **Project title/problem evidenced in the report:** Building a data warehouse and analytics system for an e-commerce business using the Brazilian E-Commerce Public Dataset by Olist.
- **Data evidenced in report:** Multiple relational CSV tables covering orders, items, payments, customers, products, sellers, reviews and geolocation; the report also proposes a Brazilian-holiday API source. It describes fact/dimension modeling and analyses of sales, products, geography, payment, delivery, sellers and reviews.
- **Technologies and roles described in report:** NiFi for ingestion, HDFS for raw/processed storage, Spark for ETL, Hive for warehouse/SQL, and Power BI for dashboarding. The report describes intended flow and architecture. Its text has sections labeled both “expected results” and “results achieved”; because the PDF slide and referenced system evidence were not fully available, those claims are not treated as independently verified implementation results.
- **Evaluation evidence:** The report describes outputs/KPIs but the supplied source file `etl_olist.py` and inaccessible slide were not used to verify run results in this review. No performance benchmark was verified.
- **Strengths to learn from:** Good relational modeling and business questions; ties data-quality transformation to analytical facts/dimensions; report includes system architecture and experiment chapters.
- **Limitations to account for:** Olist is a modest-sized educational dataset, so a project using it should be candid that a cluster is educational unless a scale experiment is designed. This topic is already represented in the references. The official dataset license/terms should be checked before reuse or redistribution.
- **Evidence paths:** Report DOCX sections on problem/objectives, dataset, architecture, ETL, fact/dimension design, analyses and results; `etl_olist.py` is present but was not run.

## 5. Security-log analytics sample

**Available files:** `Báo cáo đề tài Log Analystics.docx`, `Log_Analytics_Slides.pdf`, and `Log-Analytics.zip`.

- **Slides:** **NOT REVIEWED**. The DOCX report and nested ZIP listing were reviewed; the PDF slide deck did not yield usable extracted text and was not visually rendered.
- **Project title/problem evidenced in report:** Log analytics for security operations, combining real-time SIEM alerts with historical Big Data analysis to find low-and-slow SSH brute-force patterns.
- **Data and architecture described:** Wazuh SSH alerts, JSON extraction, HDFS storage, Spark ETL to partitioned Snappy Parquet, historical Spark hunting, and feeding findings back into Wazuh. The report describes a three-VM host-only setup, with Wazuh in Docker and a single-node Hadoop/Spark environment.
- **Methods/evaluation described:** Wazuh correlation rules and Active Response; Spark aggregations by source IP and day. The report claims 8,397 alerts processed and reports eight test scenarios as passed, including three attack reruns and detection of a simulated slow pattern. These are claims in the supplied report; this review did not rerun the environment. The report itself identifies limits: 16 GB host memory, single-node Big Data, partly simulated multi-day data, manual batch transfer, and SSH-only scope.
- **Code package contents:** Shell and Python scripts for setup, alert export/import, HDFS push, ETL, hunting, slow-pattern generation and finding export, plus Hadoop config and Wazuh rules. Files were listed but not executed.
- **Strengths to learn from:** A defensible problem statement, connected data flow, measurable scenarios, report-level limitations, and explicit explanation of the difference between immediate SIEM detection and historical analysis.
- **Limitations to account for:** The supplied results depend on a specialized VM/security stack and a partly simulated time span. Reproducing the full environment is resource-intensive on the inspected machine and should not be assumed.
- **Evidence paths:** DOCX chapters 2–4; nested `Log-Analytics.zip` listing includes `bigdata/etl_alerts.py`, `hunting.py`, `slow_hunt.py`, `gen_slow.py`, Wazuh rules/setup and HDFS config.

## Cross-reference takeaways

1. Strong SIC examples connect a concrete question to a traceable dataset, a visible end-to-end flow, a small number of tools with stated roles, and measurable outputs.
2. A report should separate proposed components from components actually run. Claims like “distributed” require a real multi-node run; local Spark or a few thousand sample records need precise labels.
3. Useful evidence includes record counts before/after cleaning, schema/null/duplicate checks, experiment inputs and commands, output logs, and real dashboard screenshots.
4. The two Amazon review samples and the Olist warehouse sample make those directions less original for this capstone. A distinct public-data problem is preferable.
5. Do not copy report prose, code, identities, secrets, or supplied data. All reference findings are for design learning only.

## Files that remain unreviewed

Remaining unreviewed PDFs: the e-commerce sample slide deck; the Beauty-review report and slide PDFs; the Brazilian e-commerce slide deck; and the security-log analytics slide deck. The recommendation sample code appendix and slides were text-extracted but not visually inspected. The text parser was experimental and some Vietnamese font mappings are imperfect. If detailed review of the remaining files is needed, provide DOCX/PPTX or extracted text, or enable a reliable PDF reader/extractor. This report does not claim those remaining files were reviewed.
