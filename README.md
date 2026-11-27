# Phân tích nhu cầu và chất lượng dữ liệu NYC Yellow Taxi bằng Apache Spark

Đồ án SIC xây dựng pipeline batch có thể chạy lại trên 12 tệp TLC Yellow Taxi năm 2024. Câu hỏi nghiên cứu tập trung vào nhu cầu đi lại theo thời gian/khu vực, chất lượng bản ghi và cách thời gian/kích thước xử lý thay đổi khi Spark local đọc nhiều tháng hơn.

## Trạng thái hiện tại

- Đã chốt đề tài, kiến trúc và phạm vi trong `docs/PROJECT_PROPOSAL.md`.
- Đã tải 12 tệp Parquet và bảng zone lookup từ trang chính thức TLC.
- Đã dùng Spark 4.3.0 local để đếm **41,169,720 dòng** taxi, đọc được schema thống nhất 19 cột; lookup có 265 dòng, 4 cột. Raw trip data chiếm 693,001,713 byte.
- SHA-256, URL, thời điểm tải, byte, schema và row count được lưu trong `data/metadata/`.
- Silver ETL đã chạy và kiểm tra trên đủ 12 tháng: 41,169,720 dòng nguồn, 41,155,786 accepted, 13,934 quarantine. Gold demand/quality đã được tạo từ Silver và xác minh pilot/toàn năm bằng Spark. Controlled experiments Phase 4 và dashboard Phase 5 đã chạy/kiểm chứng. Deliverables báo cáo/slide Phase 6 đã tạo; native Office render DOCX/PPTX **NOT RUN**, nên Phase 6 chưa được đánh dấu hoàn tất.
- Spark chạy local trong một máy Windows, không phải cụm nhiều node.

## Kiến trúc

```mermaid
flowchart LR
  TLC[TLC Parquet + zone lookup] --> RAW[Raw bất biến, ngoài Git]
  RAW --> SPARK[PySpark local trong Docker]
  SPARK --> SILVER[Silver accepted và rejected]
  SILVER --> GOLD[Gold demand + quality Parquet]
  GOLD --> DB[DuckDB]
  DB --> DASH[Streamlit]
  SPARK --> EVIDENCE[Manifest, logs, metrics]
```

Chi tiết và giới hạn: [Kiến trúc](docs/SYSTEM_ARCHITECTURE.md), [luồng dữ liệu](docs/DATA_FLOW.md), [kế hoạch triển khai](docs/IMPLEMENTATION_PLAN.md).

## Công nghệ

Docker Compose, Apache Spark/PySpark 4.3.0, Python 3.10, Java 21 và Parquet. DuckDB/Streamlit chạy trong service dashboard riêng, chỉ đọc Gold data đã xác minh. Không dùng ML, Kafka, Hive, HDFS hay multi-node cluster trong phạm vi đã duyệt.

## Nguồn dữ liệu và điều khoản

- NYC TLC [Trip Record Data](https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page)
- [Yellow Taxi Data Dictionary](https://www.nyc.gov/assets/tlc/downloads/pdf/data_dictionary_trip_records_yellow.pdf)
- Điều khoản [NYC.gov Terms of Use](https://www.nyc.gov/main/terms-of-use)

TLC cho biết dữ liệu do nhà cung cấp công nghệ gửi và TLC không đảm bảo độ chính xác. Chưa xác nhận license riêng cho file trực tiếp, vì vậy raw chỉ lưu local và không commit/phân phối lại. Chi tiết nguồn, hạn chế và metadata quan sát: [Dataset Card](docs/DATASET_CARD.md).

## Yêu cầu môi trường

- Windows 11 với Docker Desktop Linux containers/WSL 2 đang chạy.
- Ít nhất 4 CPU khả dụng và 8 GB RAM cho Spark container; máy kiểm tra có 12 logical processors, RAM 15.7 GB.
- Ít nhất khoảng 4 GB trống để chứa raw, Silver (đã sinh thực tế khoảng 1.09 GB) và staging khi chạy lại; Gold và benchmark cần thêm dung lượng.
- Git để quản lý mã. Không cần cài Python/Java/Spark riêng trên host.

## Cài đặt và lấy dữ liệu

Mở PowerShell ở thư mục dự án. Khởi động Docker Desktop trước, sau đó:

```powershell
docker compose config --quiet
docker compose up -d
docker compose exec spark python3 /workspace/scripts/acquire_data.py
docker compose exec spark python3 /workspace/src/nyc_taxi/profile_sources.py
docker compose exec spark python3 /workspace/scripts/run_silver_etl.py --month 1
# Chỉ chạy toàn năm sau khi pilot một tháng đạt kiểm thử
docker compose exec spark python3 /workspace/scripts/run_silver_etl.py --all
# Gold: pilot và validation một tháng trước khi xử lý toàn năm
docker compose exec spark python3 /workspace/scripts/run_gold_etl.py --month 1
docker compose exec spark python3 /workspace/scripts/validate_gold.py --month 1
docker compose exec spark python3 /workspace/scripts/run_gold_etl.py --all
docker compose exec spark python3 /workspace/scripts/validate_gold.py --all
```

Script tải file thiếu, tiếp tục file `.part` nếu máy chủ hỗ trợ HTTP Range, và ghi URL/thời gian/bytes/SHA-256 vào `data/metadata/acquisition_manifest.json`. Spark profile kiểm tra hash, row count và schema trong `data/metadata/observed_source_profile.json`. Raw data nằm trong `data/raw/` và bị Git ignore.
Silver ETL đọc từng file Parquet tháng, ghi accepted/rejected theo `data/silver/year=2024/month=MM/`, ghi thống kê thực tế vào `results/metrics/` và publish partition tháng theo staging/overwrite để chạy lại không append dữ liệu.
Gold chỉ đọc Silver, ghi bốn dataset Parquet partition theo `year/month`; chi tiết grain, schema, công thức và NULL/anomaly semantics nằm trong `docs/DATA_DICTIONARY.md`. Gold publisher stage các output tháng và rollback các output đã thay nếu publish bị lỗi.

Phase 4 benchmarks (do not rerun Silver or Gold ETL):

```powershell
docker compose exec spark python3 /workspace/scripts/run_experiments.py --scaling --repetitions 3
docker compose exec spark python3 /workspace/scripts/run_experiments.py --format-comparison --repetitions 3
```

The scaling experiment aggregates fixed Silver accepted month ranges (January; January–March; January–June; all 12 months) using the same three demand aggregations as Gold. For format comparison, both temporary January inputs are written from the same demand-column projection of Silver accepted: projected Parquet and CSV. CSV uses the explicit projected-Parquet schema; inference is disabled. Preparation time is reported separately from measured reads and aggregation. Each experiment writes JSON metrics under `results/metrics/` and temporary Parquet/CSV artifacts under an ignored unique `data/benchmark_tmp/` directory, which the script removes after recording results. Session startup is reported separately; OS page cache is not controlled.

Phase 4 completed with three repetitions per workload/format. Scaling median elapsed times were 18.229s (1 month), 33.058s (3), 71.395s (6), and 118.400s (12), all on Spark `local[4]` in the 4-CPU/8-GiB container. January format comparison processed 2,963,736 rows for both formats; median measured read times were 3.207s for projected Parquet and 6.989s for CSV, and median end-to-end aggregation-run times were 14.461s and 18.364s respectively. All paired output aggregations reconciled. These are local observations only, not a distributed-scaling or general format-performance claim. Detailed evidence is in `docs/TEST_REPORT.md` and the `phase4_*` metrics/log files.

## Dashboard Phase 5

Dashboard Streamlit tiếng Việt truy vấn trực tiếp bốn Gold Parquet datasets bằng DuckDB. App chỉ đọc `data/gold/`, không mount raw/Silver hoặc hiển thị trip-level records. Từ project root, chạy dashboard container riêng:

```powershell
docker compose up -d --build dashboard
```

Sau đó mở `http://localhost:8501`. Service chỉ bind localhost, mount Gold read-only và được giới hạn ở 1 CPU / 2 GiB RAM. Để chạy trực tiếp trên host, cài dependencies đã pin rồi chạy:

```powershell
py -3.10 -m pip install -r requirements-dashboard.txt
py -3.10 -m streamlit run dashboard/app.py
```

Tùy chọn này cần Python 3.10 và Python Launcher đã cài; Docker Compose là cách chạy được kiểm chứng trong workspace. Lệnh host mặc định tìm Gold trong `data/gold/`; chỉ đặt `NYC_TAXI_GOLD_ROOT` nếu Gold nằm ở vị trí khác. Nếu ứng dụng báo thiếu/sai dữ liệu, xác nhận bốn thư mục Gold có Parquet Phase 3 và dashboard có quyền đọc; schema được kiểm tra trước truy vấn.

Bộ lọc tháng/ngày áp dụng cho nhu cầu và khu vực. `quality_summary` có grain tháng nên chỉ áp dụng bộ lọc tháng. Drop-off zones được nhóm theo pickup time bucket theo hợp đồng Gold. Smoke-check và ảnh chụp app thật ở `docs/TEST_REPORT.md` và `results/screenshots/`.

## Báo cáo và slide Phase 6

- Báo cáo kỹ thuật chỉnh sửa được: [DOCX](reports/bao_cao_ky_thuat_sic_nyc_taxi.docx); bản PDF 13 trang: [PDF](reports/bao_cao_ky_thuat_sic_nyc_taxi.pdf).
- Presentation chỉnh sửa được: [PPTX 15 slide](reports/presentation_sic_nyc_taxi.pptx); bản PDF 15 trang: [PDF slide](reports/presentation_sic_nyc_taxi.pdf).
- Biểu đồ sinh từ metrics đã lưu tại `reports/figures/`. DOCX/PDF content checks và artifact inventory: `reports/phase6_artifact_validation.json`, `reports/phase6_cross_format_check.log`; PDF visual QA: `reports/phase6_visual_qa.log`.
- Đã xem trực quan các trang PDF. WPS đã mở DOCX nhưng mới kiểm tra một phần; quan sát thấy bảng phạm vi nguồn chia qua trang mà không lặp header. PPTX chưa mở và WPS PDF export chưa chạy; Phase 6 còn chờ kiểm tra đầy đủ. PDF hiện tại được sinh từ cùng mô hình nội dung, không phải bản export từ WPS. Xem `docs/TEST_REPORT.md`.

## Kiểm thử

```powershell
docker compose exec spark python3 -m unittest discover -s /workspace/tests -v
```

Các bài kiểm thử gồm kiểm tra manifest/schema nguồn, unit test quy tắc Silver/Gold, đối soát 12 tháng và đọc lại output Gold Parquet để so schema, counts, reasons, flags và NULL counts với Silver. Toàn năm Silver: 41,169,720 dòng nguồn = 41,155,786 accepted + 13,934 quarantine; 4 bản sao exact duplicate được giữ trong quarantine. Mỗi năm-tháng có metrics và schema trong `results/metrics/`.

Silver full-year ETL mất **957.174 giây**. Gold full-year ETL mất **281.361 giây** và Spark reread validation mất **76.519 giây**; đã tạo **2,527,586** hàng Gold, tổng Parquet **104,445,426 bytes**. Ba bảng demand cộng lại khớp **41,155,786** hàng Silver accepted; toàn bộ 12 tháng đều qua kiểm tra. Các lần chạy dùng Spark local[4], container giới hạn 4 CPU/8 GB; đây không phải benchmark multi-node. Metrics chi tiết tại `results/metrics/phase3_gold_etl.json` và `results/metrics/phase3_gold_validation.json`. Accepted Silver Parquet chiếm 1,091,910,157 bytes; quarantine chiếm 1,076,271 bytes. Năm trường optional có 4,091,232 NULL mỗi trường trước xử lý (9,9375%) và 4,089,638 mỗi trường trong accepted (9,9370%); không impute. Xem `docs/TEST_REPORT.md` để biết chi tiết.

## Giới hạn và kết quả

Đã có kết quả Silver/Gold, Phase 4 experiments và dashboard Phase 5 được chạy/kiểm chứng trên Gold thực. Báo cáo và slide Phase 6 đã tạo nhưng native render DOCX/PPTX **NOT RUN**. Local Spark không chứng minh horizontal scaling. Bản ghi TLC không đại diện toàn bộ chuyến đi trong NYC; `tip_amount` không gồm tiền tip mặt.

## Tài liệu

- [Kế hoạch triển khai](docs/IMPLEMENTATION_PLAN.md)
- [Đề xuất dự án](docs/PROJECT_PROPOSAL.md)
- [Từ điển dữ liệu](docs/DATA_DICTIONARY.md)
- [Tiến độ](docs/PROGRESS.md)
- [Báo cáo môi trường](docs/ENVIRONMENT_REPORT.md)

## GitHub

Git repository cục bộ đã tồn tại và nhánh `main` đang track `origin/main`; Phase 2 đã merge tại `3a1cc03`. Phiên này không tạo repository, không commit và không push; thay đổi Phase 3–6 vẫn là local changes.
