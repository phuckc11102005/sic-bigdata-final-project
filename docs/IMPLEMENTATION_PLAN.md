# Kế hoạch triển khai

**Đề tài đã duyệt:** *Analyzing NYC Yellow Taxi Demand and Data Quality with Apache Spark*
**Phạm vi dữ liệu:** 12 tệp Yellow Taxi năm 2024 và bảng TLC Taxi Zone Lookup.
**Kiến trúc đã chốt:** Docker Compose, Spark/PySpark local mode, Parquet; DuckDB và Streamlit ở giai đoạn trình bày. Không triển khai HDFS/Kafka/Hive/ML vì không phục vụ câu hỏi nghiên cứu và vượt nhu cầu của môi trường một máy.

## Công nghệ và lý do

| Công nghệ | Vai trò |
|---|---|
| Docker Compose | Đóng gói runtime nhất quán trên Windows; giới hạn dịch vụ ở 4 CPU và 8 GB RAM. |
| Apache Spark 4.3.0 / PySpark 4.3.0 | Đọc Parquet, kiểm tra dữ liệu, ETL và benchmark tăng dần số tháng. Chỉ chạy local trên máy này. |
| Python 3.10 / Java 21 | Runtime của script lấy dữ liệu và Spark; cung cấp từ image, không cài riêng trên Windows. |
| Parquet | Raw nguồn và dữ liệu phân tích dạng cột; CSV chỉ dùng cho so sánh định dạng có kiểm soát. |
| DuckDB + Streamlit | Truy vấn Gold và dashboard sau khi pipeline sinh kết quả thực. |
| Git | Quản lý mã/tài liệu theo các mốc; repository cục bộ đã tồn tại trên `main`, đang track `origin/main`. |

## Cấu trúc thư mục mục tiêu

```text
.
├── data/                 # raw và outputs, loại khỏi Git
│   ├── raw/tlc_yellow_2024/
│   ├── metadata/
│   ├── silver/            # accepted / rejected
│   └── gold/
├── src/nyc_taxi/         # profiling, ETL và analytics
├── scripts/              # acquisition và lệnh tiện ích
├── dashboard/            # Streamlit, chỉ đọc Gold
├── tests/                # kiểm tra schema, quy tắc chất lượng, tích hợp
├── docs/                 # kiến trúc, kế hoạch, test, báo cáo tiếng Việt
├── results/
│   ├── logs/
│   ├── metrics/
│   ├── charts/
│   └── screenshots/
└── reports/              # DOCX/PDF và slide khi có kết quả xác thực
```

Chỉ tạo thư mục khi có artifact thực tế cần lưu; raw và kết quả sinh được giữ ngoài Git. Hiện chưa tạo dashboard/report rỗng.

## Các giai đoạn

| Giai đoạn | Công việc và đầu ra kiểm chứng | Trạng thái |
|---|---|---|
| 0. Khảo sát và duyệt hướng | Kiểm tra workspace/máy/tài liệu tham khảo; so sánh 5 đề tài; duyệt đề tài, phạm vi và kiến trúc. | Hoàn tất trước lượt này; xem tài liệu Phase 0. |
| 1. Nguồn dữ liệu và môi trường chạy | Kiểm tra Docker/Spark; tải nguồn TLC; tạo manifest URL/thời gian/byte/SHA-256; Spark xác minh hash, schema, số dòng; kiểm thử nguồn. | Hoàn tất; 5/5 kiểm thử nguồn đạt. |
| 2. Hợp đồng dữ liệu và chất lượng | Chuẩn hóa schema, xác định quy tắc và reason code; giữ reject; kiểm tra số lượng trước/sau, zone join và khả năng chạy lại. | Hoàn tất; 12 tháng đã đối soát, đọc lại output đạt, 7/7 kiểm thử PASS. Xem `TEST_REPORT.md`. |
| 3. Silver và Gold | Xử lý theo tháng; tạo accepted/rejected Parquet và aggregate theo giờ/ngày/zone; lưu log và metrics; kiểm tra reconcile. | Hoàn tất: Silver merge tại `3a1cc03`; Gold pilot tháng 1 và full-year ETL/validation PASS. 4 Gold Parquet datasets và metrics thực tế đã có. |
| 4. Thực nghiệm | Chạy workload 1/3/6/12 tháng; so sánh CSV/Parquet trên cùng tháng; lưu cấu hình, thời gian, kích thước, số lần chạy và hạn chế. | Hoàn tất: 3 repetitions cho mỗi workload; 3 cặp CSV/projected-Parquet; kiểm tra aggregate PASS; 18/18 tests PASS. Chỉ là kết quả Spark local single-machine; xem `TEST_REPORT.md` và `PROGRESS.md`. |
| 5. Dashboard và bằng chứng | Dashboard lấy dữ liệu Gold thật; kiểm tra trạng thái lỗi/rỗng; chụp ảnh từ ứng dụng đang chạy. | Hoàn tất: Streamlit/DuckDB đọc 4 Gold datasets; schema/filter/empty/error cases đã kiểm tra; dashboard tests 5/5 PASS; regression 23 tests (18 PASS, 5 SKIP do dependencies riêng); app smoke-check đạt, screenshots tại `results/screenshots/`. |
| 6. Tài liệu và báo cáo | Báo cáo tiếng Việt DOCX/PDF, slide PPTX, biểu đồ từ metrics đã xác minh; kiểm tra nội dung và render/layout. | Đã tạo DOCX (13 trang PDF) và PPTX (15 slide/PDF); cấu trúc, nội dung và PDF visual QA PASS. WPS đã mở DOCX nhưng mới kiểm tra một phần (**SAMPLE ONLY**); PPTX chưa mở, WPS PDF export chưa chạy. Phát hiện bảng nguồn bị tách trang không lặp header; Phase 6 chưa complete. |
| 7. Git và bàn giao | Commit cục bộ theo milestone; rà secrets/file lớn; fresh-clone check. Không tạo GitHub repo/push nếu chưa được xác nhận. | Repo cục bộ đang track `origin/main`; Phase 2 đã merge tại `3a1cc03`; các thay đổi Phase 3–6 chưa commit. Không tạo repo hoặc push. |

## Quy tắc chuyển giai đoạn

- Không chuyển ETL sang Gold trước khi schema tháng và quy tắc reject được kiểm chứng.
- Mỗi giai đoạn ghi lệnh thực chạy, log, trạng thái kiểm thử và commit phù hợp; số liệu chưa chạy phải ghi **NOT RUN**.
- Nếu kiểm thử thất bại: lưu lỗi, xác định nguyên nhân, sửa nhỏ nhất, chạy lại lỗi và kiểm tra hồi quy liên quan.
- Benchmark Spark được mô tả là local single-machine. Không suy diễn hiệu năng cụm nhiều node.
- Dashboard chỉ truy vấn Gold aggregate đã xác minh; không mount raw/Silver và không hiển thị trip-level data.
- Không tải raw data, secrets, reference archives hoặc dữ liệu cá nhân lên GitHub.

## Rủi ro cần theo dõi

- Tất cả 12 tệp đã tải khoảng 693 MB; xử lý toàn năm cần theo dõi RAM/đĩa và tránh collect trip-level.
- TLC cảnh báo dữ liệu nhà cung cấp có thể thiếu chính xác; số liệu mô tả bản ghi gửi lên, không đại diện toàn bộ phương tiện đi lại NYC.
- Chưa xác nhận license riêng cho file Parquet; giữ raw local và trích dẫn trang/điều khoản TLC.
- `timestamp_ntz` cần giữ nghĩa timestamp địa phương của dữ liệu nguồn, tránh tự gán UTC.
