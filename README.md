# Phân tích nhu cầu và chất lượng dữ liệu NYC Yellow Taxi bằng Apache Spark

Đồ án SIC xây dựng pipeline batch có thể chạy lại trên 12 tệp TLC Yellow Taxi năm 2024. Câu hỏi nghiên cứu tập trung vào nhu cầu đi lại theo thời gian/khu vực, chất lượng bản ghi và cách thời gian/kích thước xử lý thay đổi khi Spark local đọc nhiều tháng hơn.

## Trạng thái hiện tại

- Đã chốt đề tài, kiến trúc và phạm vi trong `docs/PROJECT_PROPOSAL.md`.
- Đã tải 12 tệp Parquet và bảng zone lookup từ trang chính thức TLC.
- Đã dùng Spark 4.3.0 local để đếm **41,169,720 dòng** taxi, đọc được schema thống nhất 19 cột; lookup có 265 dòng, 4 cột. Raw trip data chiếm 693,001,713 byte.
- SHA-256, URL, thời điểm tải, byte, schema và row count được lưu trong `data/metadata/`.
- Silver ETL đã chạy và kiểm tra trên đủ 12 tháng: 41,169,720 dòng nguồn, 41,155,786 accepted, 13,934 quarantine. Gold, dashboard, benchmark so sánh và báo cáo cuối: **NOT RUN**.
- Spark chạy local trong một máy Windows, không phải cụm nhiều node.

## Kiến trúc

```mermaid
flowchart LR
  TLC[TLC Parquet + zone lookup] --> RAW[Raw bất biến, ngoài Git]
  RAW --> SPARK[PySpark local trong Docker]
  SPARK --> SILVER[Silver accepted và rejected]
  SILVER --> GOLD[Gold aggregates dạng Parquet]
  GOLD --> DB[DuckDB]
  DB --> DASH[Streamlit]
  SPARK --> EVIDENCE[Manifest, logs, metrics]
```

Chi tiết và giới hạn: [Kiến trúc](docs/SYSTEM_ARCHITECTURE.md), [luồng dữ liệu](docs/DATA_FLOW.md), [kế hoạch triển khai](docs/IMPLEMENTATION_PLAN.md).

## Công nghệ

Docker Compose, Apache Spark/PySpark 4.3.0, Python 3.10, Java 21 và Parquet. DuckDB/Streamlit sẽ được thêm khi Gold data có thật. Không dùng ML, Kafka, Hive, HDFS hay multi-node cluster trong phạm vi đã duyệt.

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
```

Script tải file thiếu, tiếp tục file `.part` nếu máy chủ hỗ trợ HTTP Range, và ghi URL/thời gian/bytes/SHA-256 vào `data/metadata/acquisition_manifest.json`. Spark profile kiểm tra hash, row count và schema trong `data/metadata/observed_source_profile.json`. Raw data nằm trong `data/raw/` và bị Git ignore.
Silver ETL đọc từng file Parquet tháng, ghi accepted/rejected theo `data/silver/year=2024/month=MM/`, ghi thống kê thực tế vào `results/metrics/` và publish partition tháng theo staging/overwrite để chạy lại không append dữ liệu.

## Kiểm thử

```powershell
docker compose exec spark python3 -m unittest discover -s /workspace/tests -v
```

Các bài kiểm thử gồm kiểm tra manifest/schema nguồn, unit test quy tắc Silver, đối soát 12 tháng và đọc lại output Parquet. Toàn năm: 41,169,720 dòng nguồn = 41,155,786 accepted + 13,934 quarantine; 4 bản sao exact duplicate được giữ trong quarantine. Mỗi năm-tháng có metrics và schema trong `results/metrics/`.

Chạy đủ 12 tháng mất **957.174 giây (15 phút 57.174 giây)** (Spark local[4], container giới hạn 4 CPU/8 GB). Accepted Parquet chiếm 1,091,910,157 bytes; quarantine chiếm 1,076,271 bytes. Năm trường optional có 4,091,232 NULL mỗi trường trước xử lý (9,9375%) và 4,089,638 mỗi trường trong accepted (9,9370%); không impute. Xem `docs/TEST_REPORT.md` và `results/metrics/phase2_silver_etl.json` để biết chi tiết.

## Giới hạn và kết quả

Đã có kết quả chất lượng dữ liệu Silver và thời gian một lần chạy ETL đủ năm; phân tích demand, thí nghiệm scaling/định dạng, Gold và dashboard chưa chạy. Local Spark không chứng minh horizontal scaling. Bản ghi TLC không đại diện toàn bộ chuyến đi trong NYC; `tip_amount` không gồm tiền tip mặt.

## Tài liệu

- [Kế hoạch triển khai](docs/IMPLEMENTATION_PLAN.md)
- [Đề xuất dự án](docs/PROJECT_PROPOSAL.md)
- [Từ điển dữ liệu](docs/DATA_DICTIONARY.md)
- [Tiến độ](docs/PROGRESS.md)
- [Báo cáo môi trường](docs/ENVIRONMENT_REPORT.md)

## GitHub

Git repository cục bộ đã tồn tại và nhánh `main` đang track `origin/main`. Phiên này không tạo repository, không commit và không push. Mọi thay đổi Phase 2 hiện vẫn là thay đổi cục bộ chưa commit.
