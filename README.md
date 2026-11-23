# Phân tích nhu cầu và chất lượng dữ liệu NYC Yellow Taxi bằng Apache Spark

Đồ án SIC xây dựng pipeline batch có thể chạy lại trên 12 tệp TLC Yellow Taxi năm 2024. Câu hỏi nghiên cứu tập trung vào nhu cầu đi lại theo thời gian/khu vực, chất lượng bản ghi và cách thời gian/kích thước xử lý thay đổi khi Spark local đọc nhiều tháng hơn.

## Trạng thái hiện tại

- Đã chốt đề tài, kiến trúc và phạm vi trong `docs/PROJECT_PROPOSAL.md`.
- Đã tải 12 tệp Parquet và bảng zone lookup từ trang chính thức TLC.
- Đã dùng Spark 4.3.0 local để đếm **41,169,720 dòng** taxi, đọc được schema thống nhất 19 cột; lookup có 265 dòng, 4 cột. Raw trip data chiếm 693,001,713 byte.
- SHA-256, URL, thời điểm tải, byte, schema và row count được lưu trong `data/metadata/`.
- ETL Silver/Gold, dashboard, benchmark và báo cáo cuối: **NOT RUN**.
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
- Khoảng 1 GB trống cho raw và profile; cần thêm dung lượng cho Silver/Gold và output benchmark.
- Git để quản lý mã. Không cần cài Python/Java/Spark riêng trên host.

## Cài đặt và lấy dữ liệu

Mở PowerShell ở thư mục dự án. Khởi động Docker Desktop trước, sau đó:

```powershell
docker compose config --quiet
docker compose up -d
docker compose exec spark python3 /workspace/scripts/acquire_data.py
docker compose exec spark python3 /workspace/src/nyc_taxi/profile_sources.py
```

Script tải file thiếu, tiếp tục file `.part` nếu máy chủ hỗ trợ HTTP Range, và ghi URL/thời gian/bytes/SHA-256 vào `data/metadata/acquisition_manifest.json`. Spark profile kiểm tra hash, row count và schema trong `data/metadata/observed_source_profile.json`. Raw data nằm trong `data/raw/` và bị Git ignore.

## Kiểm thử

```powershell
docker compose exec spark python3 -m unittest discover -s /workspace/tests -v
```

Các bước ETL và benchmark sẽ được bổ sung sau khi quy tắc chất lượng được chốt bằng schema thực tế. Chưa có kết quả nào được tạo giả.

## Giới hạn và kết quả

Kết quả hiện có là kiểm chứng nguồn dữ liệu và môi trường. Chưa có kết luận về chất lượng, demand pattern hay hiệu năng ETL. Local Spark không chứng minh horizontal scaling. Bản ghi TLC không đại diện toàn bộ chuyến đi trong NYC; `tip_amount` không gồm tiền tip mặt.

## Tài liệu

- [Kế hoạch triển khai](docs/IMPLEMENTATION_PLAN.md)
- [Đề xuất dự án](docs/PROJECT_PROPOSAL.md)
- [Từ điển dữ liệu](docs/DATA_DICTIONARY.md)
- [Tiến độ](docs/PROGRESS.md)
- [Báo cáo môi trường](docs/ENVIRONMENT_REPORT.md)

## GitHub

Git repository cục bộ đã được khởi tạo cho milestone Phase 1 sau khi rà staged scope, secrets và file lớn. Chưa có GitHub remote. Tạo GitHub repository/push chỉ tiến hành sau khi kiểm tra đích và xác nhận tên/visibility theo hướng dẫn dự án.
