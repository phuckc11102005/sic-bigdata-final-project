"""Build the Vietnamese SIC report and presentation from repository evidence."""

from __future__ import annotations

import json
import re
from pathlib import Path
from xml.sax.saxutils import escape

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from PIL import Image
from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt, RGBColor
from pptx import Presentation
from pptx.dml.color import RGBColor as PptRGBColor
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches as PptInches
from pptx.util import Pt as PptPt
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import (
    Image as PdfImage,
    KeepTogether,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table as PdfTable,
    TableStyle,
)


ROOT = Path(__file__).resolve().parents[1]
REPORTS = Path(__file__).resolve().parent
FIGURES = REPORTS / "figures"
TODAY = "27-11-2026"
NAVY = "#17324D"
BLUE = "#2878A5"
TEAL = "#26A69A"
ORANGE = "#E69F00"
RED = "#C94C4C"
INK = "#263238"
MUTED = "#61717D"
LIGHT = "#F2F6F8"
WHITE = "#FFFFFF"
FONT_REGULAR = "/tmp/arial.ttf"
FONT_BOLD = "/tmp/arialbd.ttf"


def read_json(relative_path: str) -> dict:
    with (ROOT / relative_path).open(encoding="utf-8") as file:
        return json.load(file)


SILVER = read_json("results/metrics/phase2_silver_etl.json")
SILVER_VALIDATION = read_json("results/metrics/phase2_silver_validation.json")
GOLD = read_json("results/metrics/phase3_gold_etl.json")
GOLD_VALIDATION = read_json("results/metrics/phase3_gold_validation.json")
SCALING = read_json("results/metrics/phase4_scaling_experiment.json")
FORMATS = read_json("results/metrics/phase4_format_comparison.json")
SCREEN_OVERVIEW = ROOT / "results/screenshots/phase5_dashboard_overview.png"
SCREEN_QUALITY = ROOT / "results/screenshots/phase5_dashboard_quality.png"

assert SILVER["row_reconciliation_passed"] and SILVER["reject_reconciliation_passed"]
assert SILVER_VALIDATION["matches_full_etl_metrics"]
assert GOLD_VALIDATION["passed"] is True
assert SCALING["status"] == "PASS"
assert all(run["status"] == "PASS" for run in SCALING["runs"])
assert FORMATS["status"] == "PASS" and FORMATS["comparison"]["aggregation_equality_passed"]
assert len(FORMATS["comparison"]["paired_repetitions"]) == 3
assert SCREEN_OVERVIEW.is_file() and SCREEN_QUALITY.is_file()

MONTH_NAMES = ["Tháng 1", "Tháng 3", "Tháng 6", "Cả năm"]
WORKLOAD_LABELS = ["1 tháng", "3 tháng", "6 tháng", "12 tháng"]
scaling_runs = SCALING["workload_summaries"]
format_summaries = FORMATS["format_summaries"]
src_rows = SILVER["source_rows"]
accepted = SILVER["accepted_rows"]
rejected = SILVER["rejected_rows"]
reasons = SILVER["reject_counts_by_reason"]
flags = SILVER["accepted_quality_flag_counts"]
fmt_p = format_summaries["parquet"]
fmt_c = format_summaries["csv"]


def fmt_int(value: int) -> str:
    return f"{int(value):,}".replace(",", ".")


def fmt_bytes(value: int) -> str:
    return f"{int(value):,}".replace(",", ".")


def fmt_seconds(value: float) -> str:
    return f"{float(value):.3f}".replace(".", ",")


def make_figures() -> dict[str, Path]:
    FIGURES.mkdir(parents=True, exist_ok=True)
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 10,
            "axes.titlesize": 13,
            "axes.labelsize": 10,
            "axes.edgecolor": "#CBD5DB",
            "axes.labelcolor": INK,
            "xtick.color": MUTED,
            "ytick.color": MUTED,
            "text.color": INK,
            "figure.facecolor": WHITE,
            "axes.facecolor": WHITE,
            "savefig.facecolor": WHITE,
        }
    )
    outputs: dict[str, Path] = {}

    fig, ax = plt.subplots(figsize=(8.4, 4.1))
    medians = [run["elapsed_wall_seconds"]["median"] for run in scaling_runs]
    lower = [m - run["elapsed_wall_seconds"]["min"] for m, run in zip(medians, scaling_runs)]
    upper = [run["elapsed_wall_seconds"]["max"] - m for m, run in zip(medians, scaling_runs)]
    ax.bar(WORKLOAD_LABELS, medians, color=[TEAL, BLUE, BLUE, NAVY], width=0.62, zorder=3)
    ax.errorbar(
        WORKLOAD_LABELS,
        medians,
        yerr=[lower, upper],
        fmt="none",
        ecolor=INK,
        capsize=4,
        linewidth=1.2,
        zorder=4,
    )
    for index, value in enumerate(medians):
        ax.text(index, value + upper[index] + 2.5, f"{value:.3f} s", ha="center", fontsize=9)
    ax.set_ylabel("Thời gian workload (giây)")
    ax.set_title("Spark local: thời gian median theo số tháng")
    ax.set_ylim(0, max(run["elapsed_wall_seconds"]["max"] for run in scaling_runs) * 1.24)
    ax.grid(axis="y", color="#E5ECEF", linewidth=0.8, zorder=0)
    ax.spines[["top", "right", "left"]].set_visible(False)
    fig.text(
        0.01,
        0.01,
        "Mỗi cột: median của 3 lần chạy; thanh sai số: min–max. Spark local[4], OS page cache không kiểm soát.",
        color=MUTED,
        fontsize=8,
    )
    fig.tight_layout(rect=(0, 0.06, 1, 1))
    outputs["scaling"] = FIGURES / "phase4_scaling_median.png"
    fig.savefig(outputs["scaling"], dpi=180, bbox_inches="tight")
    plt.close(fig)

    fig, axes = plt.subplots(1, 3, figsize=(10.5, 3.9))
    names = ["Parquet", "CSV"]
    colors_pair = [TEAL, ORANGE]
    parquet = format_summaries["parquet"]
    csv = format_summaries["csv"]
    datasets = [
        (
            "Dung lượng input (MB)",
            [parquet["input_bytes"] / 1_000_000, csv["input_bytes"] / 1_000_000],
            "MB thập phân",
        ),
        (
            "Đọc input median (s)",
            [parquet["input_load_seconds"]["median"], csv["input_load_seconds"]["median"]],
            "giây",
        ),
        (
            "Tổng workload median (s)",
            [parquet["elapsed_wall_seconds"]["median"], csv["elapsed_wall_seconds"]["median"]],
            "giây",
        ),
    ]
    for ax, (title, values, unit) in zip(axes, datasets):
        bars = ax.bar(names, values, color=colors_pair, width=0.58)
        ax.set_title(title, fontsize=11)
        ax.set_ylabel(unit, fontsize=8)
        ax.grid(axis="y", color="#E5ECEF", linewidth=0.7, zorder=0)
        ax.set_axisbelow(True)
        ax.spines[["top", "right", "left"]].set_visible(False)
        for bar, value in zip(bars, values):
            ax.text(bar.get_x() + bar.get_width() / 2, value, f"{value:.2f}", ha="center", va="bottom", fontsize=8)
    fig.suptitle("So sánh một workload tháng 01/2024 · cùng projection và aggregation", fontsize=13)
    fig.text(
        0.01,
        0.01,
        "3 lần chạy ghép cặp; tổng workload không gồm chuẩn bị input và khởi động Spark. CSV dùng schema tường minh.",
        color=MUTED,
        fontsize=8,
    )
    fig.tight_layout(rect=(0, 0.08, 1, 0.91))
    outputs["formats"] = FIGURES / "phase4_csv_vs_parquet.png"
    fig.savefig(outputs["formats"], dpi=180, bbox_inches="tight")
    plt.close(fig)

    fig, ax = plt.subplots(figsize=(8.4, 4.0))
    categories = ["Nguồn raw", "Accepted Silver", "Rejected Silver"]
    values = [SILVER["source_rows"], SILVER["accepted_rows"], SILVER["rejected_rows"]]
    bars = ax.bar(categories, values, color=[BLUE, TEAL, ORANGE], width=0.62)
    for bar, value in zip(bars, values):
        ax.text(bar.get_x() + bar.get_width() / 2, value, fmt_int(value), ha="center", va="bottom", fontsize=9)
    ax.set_ylabel("Số bản ghi")
    ax.set_title("Đối soát dữ liệu Silver năm 2024")
    ax.set_ylim(0, max(values) * 1.2)
    ax.ticklabel_format(axis="y", style="plain")
    ax.grid(axis="y", color="#E5ECEF", linewidth=0.8, zorder=0)
    ax.spines[["top", "right", "left"]].set_visible(False)
    fig.text(0.01, 0.01, "Raw = accepted + rejected. Cột rejected nhỏ hơn nhiều; nhãn hiển thị giá trị chính xác.", color=MUTED, fontsize=8)
    fig.tight_layout(rect=(0, 0.06, 1, 1))
    outputs["silver"] = FIGURES / "phase2_silver_reconciliation.png"
    fig.savefig(outputs["silver"], dpi=180, bbox_inches="tight")
    plt.close(fig)

    output_rows = GOLD["output_rows"]
    gold_names = ["demand_by_time", "demand_by_pickup_zone", "demand_by_dropoff_zone", "quality_summary"]
    gold_labels = ["Theo thời gian", "Theo pickup zone", "Theo drop-off zone", "Quality summary"]
    gold_values = [output_rows[name] for name in gold_names]
    fig, ax = plt.subplots(figsize=(8.4, 4.0))
    bars = ax.barh(gold_labels[::-1], gold_values[::-1], color=[ORANGE, BLUE, BLUE, TEAL][::-1], height=0.58)
    ax.set_xscale("log")
    ax.set_xlabel("Số hàng Parquet (thang log)")
    ax.set_title("Quy mô các Gold datasets · grain khác nhau")
    ax.grid(axis="x", color="#E5ECEF", linewidth=0.8, zorder=0)
    ax.spines[["top", "right", "left"]].set_visible(False)
    for bar, value in zip(bars, gold_values[::-1]):
        ax.text(value * 1.08, bar.get_y() + bar.get_height() / 2, fmt_int(value), va="center", fontsize=8)
    fig.text(0.01, 0.01, "Số hàng của các aggregate table; không phải số chuyến. Mỗi demand table trip_count sum khớp accepted.", color=MUTED, fontsize=8)
    fig.tight_layout(rect=(0, 0.06, 1, 1))
    outputs["gold"] = FIGURES / "phase3_gold_output_rows.png"
    fig.savefig(outputs["gold"], dpi=180, bbox_inches="tight")
    plt.close(fig)
    return outputs


FIGURES_MAP = make_figures()
FIGURES_MAP["screenshot_overview"] = SCREEN_OVERVIEW
FIGURES_MAP["screenshot_quality"] = SCREEN_QUALITY

# Blocks are the shared content source for the editable DOCX and its PDF.
BLOCKS: list[dict] = []


def h(level: int, text: str) -> None:
    BLOCKS.append({"kind": "heading", "level": level, "text": text})


def p(text: str) -> None:
    BLOCKS.append({"kind": "paragraph", "text": text})


def bullets(items: list[str]) -> None:
    BLOCKS.append({"kind": "bullets", "items": items})


def table(caption: str, headers: list[str], rows: list[list[str]], widths: list[float] | None = None) -> None:
    BLOCKS.append({"kind": "table", "caption": caption, "headers": headers, "rows": rows, "widths": widths})


def figure(key: str, caption: str, source: str) -> None:
    BLOCKS.append({"kind": "figure", "path": str(FIGURES_MAP[key]), "caption": caption, "source": source})


def pagebreak() -> None:
    BLOCKS.append({"kind": "pagebreak"})


def create_report_blocks() -> None:
    src_rows = SILVER["source_rows"]
    accepted = SILVER["accepted_rows"]
    rejected = SILVER["rejected_rows"]
    reasons = SILVER["reject_counts_by_reason"]
    flags = SILVER["accepted_quality_flag_counts"]
    months = scaling_runs
    gold_rows = GOLD["output_rows"]
    gold_bytes = GOLD["output_bytes"]
    fmt_p = format_summaries["parquet"]
    fmt_c = format_summaries["csv"]

    h(1, "TÓM TẮT")
    p(
        "Đồ án xây dựng và kiểm chứng một quy trình batch phân tích dữ liệu NYC Yellow Taxi năm 2024. "
        "Nguồn gồm 12 tệp Parquet tháng do NYC Taxi and Limousine Commission (TLC) công bố và bảng tra cứu taxi zone. "
        "Spark/PySpark chạy local trong Docker; dữ liệu được giữ ở Raw, làm sạch thành Silver accepted/rejected, "
        "tổng hợp thành bốn Gold Parquet datasets và trình bày bằng dashboard Streamlit truy vấn DuckDB."
    )
    p(
        f"Toàn bộ {fmt_int(src_rows)} dòng nguồn được đối soát thành {fmt_int(accepted)} accepted và "
        f"{fmt_int(rejected)} rejected; phép cộng khớp chính xác. Gold gồm 8.783 hàng theo thời gian, "
        "1.061.640 hàng theo pickup zone, 1.456.932 hàng theo drop-off zone và 231 hàng quality summary. "
        "Kiểm thử đọc lại Silver/Gold đã xác nhận schema và đối soát các tháng. Dashboard đã truy vấn Gold thật."
    )
    p(
        "Thí nghiệm Phase 4 đo cùng ba phép tổng hợp Gold-equivalent trên Silver accepted với cửa sổ 1/3/6/12 tháng "
        "và so sánh CSV–Parquet trên projection tháng 01/2024, mỗi nhóm ba lần chạy. Kết quả là quan sát local "
        "single-machine, không phải bằng chứng cluster scaling hay kết luận phổ quát về định dạng."
    )
    p(
        "Giới hạn chính: TLC ghi nhận chuyến Yellow Taxi do nhà cung cấp gửi và không bảo đảm độ chính xác; dữ liệu "
        "không đại diện mọi chuyến đi tại NYC. License riêng cho các tệp dữ liệu trực tiếp chưa được xác nhận. "
        "Không có dự đoán, suy luận nhân quả, hay phân tích chuyến cá nhân."
    )
    p("Từ khóa: Big Data; Apache Spark; PySpark; Parquet; chất lượng dữ liệu; NYC Yellow Taxi; DuckDB; Streamlit.")

    h(1, "MỤC LỤC")
    bullets(
        [
            "Tóm tắt; danh mục viết tắt, hình và bảng",
            "Chương 1. Giới thiệu",
            "Chương 2. Dữ liệu, nguồn và quy tắc chất lượng",
            "Chương 3. Kiến trúc và triển khai",
            "Chương 4. Kiểm thử, thực nghiệm và kết quả",
            "Chương 5. Hạn chế, kết luận và hướng phát triển",
            "Tài liệu tham khảo; phụ lục lệnh và evidence",
        ]
    )
    p("Mục lục được liệt kê theo cấu trúc chương; số trang có thể được cập nhật tự động trong Word sau khi chỉnh sửa.")

    h(1, "DANH MỤC VIẾT TẮT")
    table(
        "Bảng 1. Từ viết tắt",
        ["Từ viết tắt", "Ý nghĩa"],
        [
            ["ETL", "Extract – Transform – Load"],
            ["TLC", "New York City Taxi and Limousine Commission"],
            ["SIC", "Samsung Innovation Campus"],
            ["CSV", "Comma-Separated Values"],
            ["OD", "Origin–Destination (điểm đi–điểm đến)"],
            ["JVM", "Java Virtual Machine"],
            ["NULL", "Giá trị thiếu/không có trong dữ liệu"],
        ],
        [3.0, 12.5],
    )
    h(1, "DANH MỤC HÌNH VÀ BẢNG")
    bullets(
        [
            "Hình 1. Đối soát Raw → Silver năm 2024.",
            "Hình 2. Số hàng trong bốn Gold datasets (thang log).",
            "Hình 3. Median thời gian theo cửa sổ benchmark.",
            "Hình 4. CSV và Parquet trên workload tháng 01/2024.",
            "Hình 5–6. Dashboard thật: tổng quan và chất lượng.",
            "Các bảng 1–8: viết tắt, phạm vi dữ liệu, hợp đồng Gold, kết quả Silver/Gold, benchmark và kiểm thử.",
        ]
    )

    pagebreak()
    h(1, "CHƯƠNG 1. GIỚI THIỆU")
    h(2, "1.1 Bối cảnh và vấn đề")
    p(
        "Dữ liệu chuyến taxi có thể được dùng để mô tả biến động nhu cầu theo thời gian và khu vực, đồng thời làm rõ "
        "các vấn đề chất lượng của bản ghi. TLC công bố các bản ghi tháng dưới dạng Parquet và cảnh báo rằng dữ liệu "
        "do nhà cung cấp công nghệ gửi, TLC không bảo đảm độ chính xác [1]. Vì vậy, kết quả cần được hiểu là mô tả "
        "các bản ghi Yellow Taxi đã công bố, không phải thống kê toàn bộ hoạt động đi lại của thành phố."
    )
    p(
        "Bài toán kỹ thuật của đồ án là xử lý một năm dữ liệu nhiều triệu dòng một cách có thể tái chạy, giữ lại "
        "bản ghi bị từ chối để kiểm tra, tạo aggregate có hợp đồng rõ ràng và đo cùng một workload khi số tháng tăng. "
        "Spark được chọn làm nền tảng xử lý batch; trong môi trường này Spark chỉ chạy local trên một máy."
    )
    h(2, "1.2 Mục tiêu")
    bullets(
        [
            "Đọc và ghi nhận nguồn 12 tháng năm 2024 cùng schema, byte, row count và checksum.",
            "Thực hiện Silver accepted/rejected với reason codes và anomaly flags; giữ NULL tùy chọn, không impute.",
            "Sinh bốn Gold datasets từ Silver và kiểm tra schema, counts, flags, NULLs và reconciliation.",
            "Đo workload aggregate trên 1/3/6/12 tháng; so sánh CSV/Parquet trên cùng projection January.",
            "Cung cấp dashboard chỉ hiển thị aggregate và hoàn thiện tài liệu/bằng chứng SIC bằng tiếng Việt.",
        ]
    )
    h(2, "1.3 Câu hỏi nghiên cứu")
    bullets(
        [
            "RQ1: Nhu cầu Yellow Taxi thay đổi theo giờ, thứ trong tuần, tháng và pickup zone như thế nào?",
            "RQ2: Các pickup/drop-off zones riêng lẻ nào có volume cao trong các time bucket? Dự án không tạo bảng OD-pair nên không trả lời đầy đủ xếp hạng cặp zone.",
            "RQ3: Bản ghi nào bị quarantine hoặc có anomaly/NULL theo các quy tắc đã định nghĩa?",
            "RQ4: Thời gian và kích thước output của cùng workload tổng hợp thay đổi thế nào khi mở rộng cửa sổ từ 1 đến 12 tháng trong Spark local?",
            "RQ5: Trên workload cố định tháng 01/2024, CSV và Parquet khác nhau ra sao về kích thước và thời gian đo?",
        ]
    )
    h(2, "1.4 Phạm vi và cách diễn giải")
    p(
        "Phạm vi là Yellow Taxi calendar year 2024, batch processing và aggregate theo thời gian/khu vực/chất lượng. "
        "Không dùng Green Taxi, streaming, ML, HDFS, Kafka, Hive, hay cluster nhiều node. Dashboard không đọc raw/Silver "
        "và không hiển thị trip-level data. Không suy diễn quan hệ nhân quả hoặc dự báo."
    )

    h(1, "CHƯƠNG 2. DỮ LIỆU, NGUỒN VÀ CHẤT LƯỢNG")
    h(2, "2.1 Nguồn dữ liệu và phạm vi")
    p(
        "Nguồn chính là NYC TLC Trip Record Data, Yellow Taxi, 12 monthly Parquet files từ tháng 01 đến 12 năm 2024; "
        "bổ sung Taxi Zone Lookup Table để gắn tên zone/borough. Manifest ghi nhận 13 tệp tải thành công HTTP 200 "
        "vào 2026-11-23 UTC, cùng URL, bytes và SHA-256. Mười hai tệp trip có 19 cột thống nhất; tổng kích thước "
        f"trip Parquet là {fmt_bytes(693001713)} bytes. Lookup có 265 hàng, 4 cột [1][2]."
    )
    table(
        "Bảng 2. Phạm vi nguồn và giới hạn",
        ["Thuộc tính", "Quan sát / diễn giải"],
        [
            ["Nguồn", "NYC TLC Yellow Taxi Trip Record Data, 2024-01 đến 2024-12"],
            ["Số trip rows", fmt_int(src_rows)],
            ["Dung lượng trip Parquet", f"{fmt_bytes(693001713)} bytes"],
            ["Schema vật lý", "19 cột thống nhất; xác minh bằng Spark trên đủ 12 tệp"],
            ["Lookup", "265 zone records, 4 cột"],
            ["License", "Chưa xác nhận license riêng cho file tải trực tiếp; giữ raw local, không phân phối lại"],
            ["Tính đại diện", "Bản ghi Yellow Taxi do nhà cung cấp gửi; không đại diện mọi phương tiện/chuyến đi NYC"],
        ],
        [4.1, 11.4],
    )
    p(
        "TLC Yellow Taxi Data Dictionary là tài liệu logic về trường dữ liệu [2]. Physical types được lấy từ Parquet "
        "thực tế và profile Spark, không suy ra chỉ từ PDF. Schema năm 2024 có Airport_fee và không có "
        "cbd_congestion_fee; tài liệu TLC mô tả trường sau áp dụng từ năm 2025."
    )
    h(2, "2.2 Hợp đồng Silver và quy tắc")
    p(
        "Các timestamp được giữ theo nghĩa timestamp không timezone của nguồn. Required timestamps/location IDs/distance "
        "được kiểm tra; pickup timestamp phải thuộc tháng nguồn; duration phải dương; distance âm và zone không có trong "
        "lookup bị quarantine. Exact duplicate copies vượt bản giữ lại được quarantine. Năm trường optional giữ nguyên "
        "NULL; không thay bằng 0. Các trường hợp distance bằng 0, distance trên 100 miles, duration trên 24 giờ, "
        "fare âm và total âm được gắn flag, không tự động loại khỏi accepted."
    )
    table(
        "Bảng 3. Kết quả Silver năm 2024",
        ["Chỉ số", "Giá trị thực tế"],
        [
            ["Raw input rows", fmt_int(src_rows)],
            ["Accepted Silver", fmt_int(accepted)],
            ["Rejected / quarantine", fmt_int(rejected)],
            ["Row reconciliation", f"{fmt_int(src_rows)} = {fmt_int(accepted)} + {fmt_int(rejected)} (PASS)"],
            ["Thời gian ETL full-year", f"{fmt_seconds(SILVER['elapsed_seconds'])} giây (một lần chạy local)"],
            ["Accepted output bytes", fmt_bytes(SILVER["accepted_output_bytes"])],
            ["Rejected output bytes", fmt_bytes(SILVER["rejected_output_bytes"])],
        ],
        [5.2, 10.3],
    )
    figure("silver", "Hình 1. Đối soát số dòng Raw và Silver năm 2024.", "Nguồn: results/metrics/phase2_silver_etl.json.")
    table(
        "Bảng 4. Reject reasons và anomaly flags",
        ["Nhóm", "Mã / ý nghĩa", "Số dòng/flag"],
        [
            ["Reject reason", "NONPOSITIVE_TRIP_DURATION", fmt_int(reasons["NONPOSITIVE_TRIP_DURATION"])],
            ["Reject reason", "PICKUP_OUTSIDE_SOURCE_MONTH", fmt_int(reasons["PICKUP_OUTSIDE_SOURCE_MONTH"])],
            ["Reject reason", "DUPLICATE_EXACT", fmt_int(reasons["DUPLICATE_EXACT"])],
            ["Anomaly flag", "ZERO_TRIP_DISTANCE", fmt_int(flags["ZERO_TRIP_DISTANCE"])],
            ["Anomaly flag", "TRIP_DISTANCE_OVER_100_MILES", fmt_int(flags["TRIP_DISTANCE_OVER_100_MILES"])],
            ["Anomaly flag", "TRIP_DURATION_OVER_24_HOURS", fmt_int(flags["TRIP_DURATION_OVER_24_HOURS"])],
            ["Anomaly flag", "NEGATIVE_FARE_AMOUNT", fmt_int(flags["NEGATIVE_FARE_AMOUNT"])],
            ["Anomaly flag", "NEGATIVE_TOTAL_AMOUNT", fmt_int(flags["NEGATIVE_TOTAL_AMOUNT"])],
        ],
        [2.8, 8.7, 4.0],
    )
    p(
        "Reason/flag categories có thể chồng lấp theo hợp đồng dữ liệu; không cộng các mã để suy ra số bản ghi duy nhất. "
        "Mỗi một trong năm optional fields có 4.089.638 NULL trên accepted, tương ứng khoảng 9,9370% accepted rows; "
        "các NULL được bảo toàn. Gold quality_summary lưu counts/rates theo từng trường và population."
    )

    h(1, "CHƯƠNG 3. KIẾN TRÚC VÀ TRIỂN KHAI")
    h(2, "3.1 Luồng dữ liệu và thành phần")
    p(
        "Luồng đã thực thi: TLC Parquet + lookup → raw local bất biến/profile → Spark transformations → Silver "
        "accepted/rejected Parquet → Gold aggregates → DuckDB/Streamlit. Raw/source-aligned input là lớp đầu vào "
        "tương tự Bronze; không tạo một kho Bronze materialized riêng. Pipeline đọc raw để tạo Silver; Gold chỉ đọc Silver."
    )
    bullets(
        [
            "Docker Compose và Spark/PySpark 4.3.0 local[4], Python 3.10.12, Java 21.0.13; driver memory 4g, 8 shuffle partitions.",
            "Spark service được giới hạn 4 CPU và 8 GiB; dashboard service riêng giới hạn 1 CPU/2 GiB.",
            "Parquet là định dạng đầu vào và Silver/Gold; staging/publish theo tháng để rerun thay partition thay vì append.",
            "DuckDB truy vấn Gold Parquet; Streamlit hiển thị kết quả aggregate; Gold mount read-only và chỉ mở cổng localhost.",
            "Không dùng collect trip-level rows vào driver/dashboard; các truy vấn vùng được group/sum trong DuckDB, UI giới hạn top 20.",
        ]
    )
    p(
        "Kiến trúc không triển khai HDFS/Kafka/Hive vì hệ thống chỉ có môi trường local và không có yêu cầu streaming/"
        "warehouse cluster. Vì vậy, không gọi đây là hệ thống phân tán nhiều node."
    )
    h(2, "3.2 Hợp đồng Gold và grain")
    table(
        "Bảng 5. Gold datasets đã tạo và xác minh",
        ["Dataset", "Grain", "Số hàng", "Parquet bytes"],
        [
            ["demand_by_time", "source month + pickup date/hour/weekday", fmt_int(gold_rows["demand_by_time"]), fmt_bytes(gold_bytes["demand_by_time"])],
            ["demand_by_pickup_zone", "time grain + pickup zone", fmt_int(gold_rows["demand_by_pickup_zone"]), fmt_bytes(gold_bytes["demand_by_pickup_zone"])],
            ["demand_by_dropoff_zone", "time grain + drop-off zone", fmt_int(gold_rows["demand_by_dropoff_zone"]), fmt_bytes(gold_bytes["demand_by_dropoff_zone"])],
            ["quality_summary", "source month + category + code", fmt_int(gold_rows["quality_summary"]), fmt_bytes(gold_bytes["quality_summary"])],
            ["Tổng các output rows/bytes", "Nhiều grain; không phải số trip", fmt_int(sum(gold_rows.values())), fmt_bytes(sum(gold_bytes.values()))],
        ],
        [4.0, 6.3, 2.7, 2.5],
    )
    p(
        "Ba demand tables có chung trip_count = số accepted rows trong group. Mỗi demand table riêng lẻ có tổng "
        "trip_count khớp {accepted}. Không cộng row counts hoặc trip_count giữa ba bảng để tạo KPI vì cùng trips "
        "được tổng hợp ở nhiều grain. Điểm quan trọng: demand_by_dropoff_zone sử dụng pickup date/hour/weekday; "
        "nó mô tả điểm đến của chuyến khởi hành trong pickup time bucket, không phải thời gian đến."
        .format(accepted=fmt_int(accepted))
    )
    p(
        "Các measures distance/duration/fares là tổng hoặc trung bình các giá trị non-NULL theo grain; NULL không "
        "impute. tip_amount không bao gồm cash tips. Negative fare/total và các anomaly-flagged accepted trips vẫn "
        "tham gia demand aggregates; do đó tổng fare/amount là mô tả dữ liệu nguồn, không phải doanh thu kiểm toán."
    )
    figure("gold", "Hình 2. Số hàng của bốn Gold datasets (thang log; các bảng có grain khác nhau).", "Nguồn: results/metrics/phase3_gold_etl.json.")
    h(2, "3.3 Dashboard")
    p(
        "Dashboard tiếng Việt có các tab tổng quan nhu cầu, phân tích khu vực và chất lượng dữ liệu. KPI tổng trips "
        "chỉ lấy từ demand_by_time; bộ lọc tháng/ngày/borough được áp dụng theo dataset. Quality summary có grain "
        "tháng nên date filter không áp dụng. UI hiển thị accepted/rejected, reasons, anomaly flags và NULL counts/"
        "rates, với chú thích overlap. Cache có TTL 300 giây và filter được truyền vào query/cache key."
    )
    p(
        "Trong smoke-check tháng 01/2024: accepted 2.963.736; rejected 888; pickup zone đứng đầu là JFK Airport "
        "(Queens), 145.185 chuyến. Đã kiểm tra empty state khi chọn tháng/ngày không giao nhau. Screenshot dưới đây "
        "được chụp từ ứng dụng thực đang chạy; không tái dựng giao diện."
    )
    figure("screenshot_overview", "Hình 3. Dashboard thật — tổng quan nhu cầu và KPI toàn năm.", "Nguồn: results/screenshots/phase5_dashboard_overview.png.")
    figure("screenshot_quality", "Hình 4. Dashboard thật — bảng reason codes và ghi chú overlap/NULL.", "Nguồn: results/screenshots/phase5_dashboard_quality.png.")

    h(1, "CHƯƠNG 4. KIỂM THỬ, THỰC NGHIỆM VÀ KẾT QUẢ")
    h(2, "4.1 Kiểm thử và đối soát")
    table(
        "Bảng 6. Kết quả kiểm thử và validation theo phase",
        ["Phase / mục tiêu", "Kết quả", "Evidence chính"],
        [
            ["Phase 1: acquisition/profile", "5/5 PASS; 12 monthly files, 41.169.720 rows, schema 19 cột", "results/logs/phase1_tests.log; data/metadata/"],
            ["Phase 2: Silver tests + reread", "7/7 PASS; 41.169.720 = 41.155.786 + 13.934", "phase2_tests.log; phase2_silver_validation.json"],
            ["Phase 3: Gold tests + reread", "9/9 PASS; 12/12 tháng được validate", "phase3_tests.log; phase3_gold_validation.json"],
            ["Phase 4: benchmark tests", "18/18 PASS; 12 scaling runs + 3 paired format reps", "phase4_tests.log; phase4_*_experiment.json"],
            ["Phase 5: dashboard tests", "5/5 PASS; Spark regression 18 PASS, 5 SKIP", "phase5_dashboard_tests.log; phase5_regression_tests.log"],
            ["Phase 5: live smoke", "HTTP 200; query Gold và filter/empty state hoạt động", "phase5_gold_dashboard_smoke.log; screenshots"],
        ],
        [3.8, 7.3, 4.5],
    )
    p(
        "Five dashboard helper tests are skipped inside Spark because DuckDB/Streamlit dependencies live in the separate "
        "dashboard image; the same five tests passed in that image. Suite Spark phát hiện 23 tests: 18 pass, 5 skip. "
        "Các con số này không gộp thành một test run duy nhất."
    )
    h(2, "4.2 Thiết kế benchmark scaling")
    p(
        "Benchmark không chạy lại acquisition, Silver ETL hay Gold ETL. Input là Silver accepted hiện có; cùng ba "
        "Gold-equivalent aggregations chạy trên cửa sổ cố định Jan, Jan–Mar, Jan–Jun, Jan–Dec năm 2024. Mỗi workload "
        "chạy ba repetitions trong một Spark/JVM session cho mỗi invocation; session startup được đo riêng. Input "
        "DataFrame dùng DISK_ONLY trong repetition rồi unpersist. Spark master local[4], driver 4g, 8 shuffle partitions, "
        "adaptive query execution enabled; CPU limit 4, RAM 8 GiB."
    )
    p(
        "Cache của OS/page cache không được điều khiển hoặc flush. Vì vậy ba lần chạy giảm bất định nhưng không tạo "
        "cold-cache benchmark hoàn toàn; kết quả không thể khái quát sang cluster khác hoặc workload khác."
    )
    table(
        "Bảng 7. Scaling workload và kết quả đo",
        ["Cửa sổ", "Input rows", "Median (s)", "Min–max (s)", "Output rows"],
        [
            [
                WORKLOAD_LABELS[i],
                fmt_int(run["input_rows"]),
                fmt_seconds(run["elapsed_wall_seconds"]["median"]),
                f"{fmt_seconds(run['elapsed_wall_seconds']['min'])}–{fmt_seconds(run['elapsed_wall_seconds']['max'])}",
                fmt_int(run["output_rows"]),
            ]
            for i, run in enumerate(months)
        ],
        [2.5, 3.2, 2.8, 3.6, 3.4],
    )
    figure("scaling", "Hình 5. Median và min–max elapsed wall-clock theo workload.", "Nguồn: results/metrics/phase4_scaling_experiment.json; n=3 mỗi cửa sổ.")
    p(
        "Median đo được tăng từ 18,229 giây cho 1 tháng lên 118,400 giây cho 12 tháng; 12 tháng xử lý "
        "41.155.786 input rows và ghi 2.527.355 demand aggregate rows qua ba output tables. Đây là quan sát của "
        "một máy với workload cụ thể; không tuyên bố Spark distributed scaling, throughput tổng quát hay tuyến tính theo số tháng."
    )
    h(2, "4.3 So sánh CSV và Parquet")
    p(
        "Cả hai input được tạo trong staging tạm từ cùng projection 17 cột của January Silver accepted; mỗi input "
        "có 2.963.736 rows và bốn data files. Parquet dùng physical schema; CSV dùng schema Silver projection tường minh, "
        "không infer. Chuẩn bị input mất 23,689 giây tổng cộng và loại khỏi measured runs; Spark session startup "
        "5,239 giây cũng được báo riêng. Mỗi định dạng có ba lần chạy ghép cặp."
    )
    table(
        "Bảng 8. CSV và Parquet — cùng projection, tháng 01/2024",
        ["Metric", "Projected Parquet", "CSV"],
        [
            ["Input bytes", fmt_bytes(fmt_p["input_bytes"]), fmt_bytes(fmt_c["input_bytes"])],
            ["Input rows / files", "2.963.736 / 4", "2.963.736 / 4"],
            ["Schema", "Physical schema", "Explicit schema; no inference"],
            ["Median read time (s)", fmt_seconds(fmt_p["input_load_seconds"]["median"]), fmt_seconds(fmt_c["input_load_seconds"]["median"])],
            ["Median aggregate/write (s)", fmt_seconds(fmt_p["aggregation_write_seconds"]["median"]), fmt_seconds(fmt_c["aggregation_write_seconds"]["median"])],
            ["Median measured workload (s)", fmt_seconds(fmt_p["elapsed_wall_seconds"]["median"]), fmt_seconds(fmt_c["elapsed_wall_seconds"]["median"])],
            ["Output equality", "3/3 paired runs PASS", "3/3 paired runs PASS"],
        ],
        [5.8, 4.8, 4.8],
    )
    figure("formats", "Hình 6. Đo dung lượng input, median read và median measured workload.", "Nguồn: results/metrics/phase4_format_comparison.json; 3 cặp.")
    p(
        "Cả ba cặp đạt schema/row-count/aggregate equality theo tolerance trong metrics. Median measured workload là "
        "14,461 giây cho projected Parquet và 18,364 giây cho CSV trong phép đo này. Kết quả là quan sát cục bộ "
        "trên một tháng/projection, không phải tuyên bố tổng quát về tốc độ định dạng. OS cache vẫn uncontrolled."
    )
    h(2, "4.4 Bàn luận")
    bullets(
        [
            "Row-level reconciliation và fresh Parquet reread chứng minh pipeline không làm mất số dòng ngoài các rules đã định nghĩa.",
            "Gold giảm dữ liệu thành các grain hữu ích cho phân tích và phục vụ dashboard mà không cần đọc trip-level ở serving layer.",
            "Reason/flag/NULL counts là nhóm chất lượng, không phải các nhóm loại trừ nhau; không cộng để tính tổng records.",
            "Benchmark thể hiện chi phí chạy cụ thể của aggregation; không cô lập mọi ảnh hưởng như OS cache và không dùng multi-node.",
            "Không thể kết luận nhu cầu taxi của toàn NYC, causal effects, hay doanh thu đã kiểm toán từ Yellow Taxi submitted records.",
        ]
    )

    h(1, "CHƯƠNG 5. HẠN CHẾ, KẾT LUẬN VÀ HƯỚNG PHÁT TRIỂN")
    h(2, "5.1 Hạn chế và rủi ro")
    bullets(
        [
            "Spark chỉ chạy local single-machine; benchmark không đánh giá horizontal scaling, fault tolerance nhiều node hay throughput cluster.",
            "OS/page cache không thể kiểm soát; các lần lặp không đồng nghĩa cold/warm OS cache chuẩn hóa.",
            "TLC không đảm bảo accuracy; dataset chỉ gồm Yellow Taxi provider-submitted records và không đại diện mọi chuyến đi tại NYC.",
            "Chưa xác nhận license riêng cho các file TLC tải trực tiếp; không phân phối raw data.",
            "Cash tips vắng mặt trong tip_amount; measures tài chính không phải doanh thu đã kiểm toán.",
            "Không có bảng OD-pair; xếp hạng pickup/drop-off được thực hiện riêng, không phân tích quan hệ tuyến đường.",
            "Exact full-row equality rerun comparison trước đó không xác minh được do Java heap; rerun counts ổn định, staging/publish test đã qua nhưng không tuyên bố byte-for-byte equality.",
        ]
    )
    h(2, "5.2 Kết luận")
    p(
        f"Đồ án đã hoàn thành một pipeline có thể kiểm chứng từ 12 raw files tới Silver/Gold và dashboard aggregate. "
        f"Trong năm 2024, {fmt_int(src_rows)} nguồn reconciled thành {fmt_int(accepted)} accepted và "
        f"{fmt_int(rejected)} rejected; Gold schema/counts được đọc lại và validate; tests/experiments được lưu trong repo. "
        "Dashboard thật phục vụ bốn Gold outputs. Những kết quả này trả lời các câu hỏi mô tả/engineering trong phạm vi đã chạy, "
        "nhưng không chứng minh distributed scaling hoặc đặc tính toàn bộ NYC travel."
    )
    h(2, "5.3 Hướng phát triển")
    bullets(
        [
            "Nếu có mục tiêu kỹ thuật phù hợp, đánh giá trên cluster nhiều node với thiết kế benchmark có kiểm soát riêng.",
            "Bổ sung Gold OD-pair dataset nếu câu hỏi về cặp nguồn–đích được phê duyệt và có validation tương ứng.",
            "Tự động hóa browser-level dashboard tests và xuất báo cáo dashboard theo filters, vẫn chỉ dùng aggregate.",
            "Xác minh điều khoản/license phù hợp trước khi chia sẻ dữ liệu nguồn hoặc sản phẩm phái sinh.",
            "Bổ sung dữ liệu năm khác chỉ sau khi kiểm tra schema drift và điều chỉnh hợp đồng dữ liệu có kiểm soát.",
        ]
    )

    h(1, "TÀI LIỆU THAM KHẢO")
    bullets(
        [
            "[1] NYC Taxi and Limousine Commission (TLC), “Trip Record Data.” https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page. Access date recorded in acquisition docs: 2026-11-23. TLC notes providers submit trip records and accuracy is not guaranteed.",
            "[2] NYC TLC, “Yellow Taxi Data Dictionary,” dated 2025-03-18. https://www.nyc.gov/assets/tlc/downloads/pdf/data_dictionary_trip_records_yellow.pdf. Used for logical field meanings; the acquired Parquet profile is the source of physical types.",
            "[3] NYC.gov, “Terms of Use.” https://www.nyc.gov/main/terms-of-use. TLC registry links to these terms; no separate direct-file dataset license was confirmed in the project's dataset card.",
            "[4] Apache Spark, Documentation, version 4.3.0. https://spark.apache.org/docs/4.3.0/. Runtime version is recorded in Phase 4 metrics.",
            "[5] Apache Parquet, Documentation. https://parquet.apache.org/docs/.",
            "[6] DuckDB, Parquet documentation. https://duckdb.org/docs/stable/data/parquet/overview.",
            "[7] Streamlit, Documentation. https://docs.streamlit.io/.",
            "[8] Docker, Compose documentation. https://docs.docker.com/compose/.",
            "Evidence nội bộ: docs/DATASET_CARD.md, docs/DATA_DICTIONARY.md, docs/TEST_REPORT.md; results/metrics/phase2_silver_etl.json, phase2_silver_validation.json, phase3_gold_etl.json, phase3_gold_validation.json, phase4_scaling_experiment.json, phase4_format_comparison.json; results/logs/phase5_*; results/screenshots/phase5_dashboard_*.png.",
        ]
    )
    h(1, "PHỤ LỤC A. LỆNH TÁI LẬP / KIỂM TRA")
    p("Các lệnh sau là lệnh đã được ghi nhận trong tài liệu dự án. Không chạy lại ETL/benchmark trong Phase 6:")
    bullets(
        [
            "Regression Spark: docker compose exec spark python3 -m unittest discover -s /workspace/tests -v",
            "Dashboard tests: docker compose exec -T dashboard python -m unittest discover -s /app/tests -p test_dashboard_data.py -v",
            "Chạy dashboard: docker compose up -d --build dashboard; mở http://localhost:8501",
            "Benchmark scaling (evidence đã có; không chạy lại khi tạo báo cáo): docker compose exec spark python3 /workspace/scripts/run_experiments.py --scaling --repetitions 3",
            "Format comparison (evidence đã có; không chạy lại): docker compose exec spark python3 /workspace/scripts/run_experiments.py --format-comparison --repetitions 3",
        ]
    )
    h(1, "PHỤ LỤC B. TRẠNG THÁI")
    p(
        "Phase 1–5 có evidence đã ghi nhận trong repository. Phase 6 report/PDF/PPTX được tạo từ các artifacts "
        "đã xác minh trong phiên này. Kiểm tra render của DOCX/PPTX bằng Microsoft Word/PowerPoint hoặc LibreOffice "
        "native: NOT RUN nếu môi trường hiện tại không có các ứng dụng đó; cấu trúc, nội dung, PDF và bố cục slide "
        "PDF được kiểm tra độc lập. Phase 7 Git commit/push không thuộc yêu cầu lần này và không thực hiện."
    )


create_report_blocks()


def set_cell_shading(cell, fill: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), fill.replace("#", ""))
    tc_pr.append(shd)


def set_cell_margins(cell, top=90, start=110, bottom=90, end=110) -> None:
    tc = cell._tc
    tc_pr = tc.get_or_add_tcPr()
    tc_mar = tc_pr.first_child_found_in("w:tcMar")
    if tc_mar is None:
        tc_mar = OxmlElement("w:tcMar")
        tc_pr.append(tc_mar)
    for margin, value in (("top", top), ("start", start), ("bottom", bottom), ("end", end)):
        node = tc_mar.find(qn(f"w:{margin}"))
        if node is None:
            node = OxmlElement(f"w:{margin}")
            tc_mar.append(node)
        node.set(qn("w:w"), str(value))
        node.set(qn("w:type"), "dxa")


def add_page_number(paragraph) -> None:
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = paragraph.add_run("SIC · Báo cáo kỹ thuật · ")
    run.font.size = Pt(8)
    run.font.color.rgb = RGBColor(97, 113, 125)
    field = OxmlElement("w:fldSimple")
    field.set(qn("w:instr"), "PAGE")
    paragraph._p.append(field)


def add_docx_rich_text(paragraph, text: str) -> None:
    parts = re.split(r"(\*\*.*?\*\*)", text)
    for part in parts:
        if not part:
            continue
        is_bold = part.startswith("**") and part.endswith("**")
        run = paragraph.add_run(part[2:-2] if is_bold else part)
        run.bold = is_bold
        run.font.name = "Arial"
        run._element.rPr.rFonts.set(qn("w:eastAsia"), "Arial")
        run.font.size = Pt(10.5)


def make_docx() -> Path:
    doc = Document()
    section = doc.sections[0]
    section.page_width = Cm(21)
    section.page_height = Cm(29.7)
    section.top_margin = Cm(2.1)
    section.bottom_margin = Cm(2.0)
    section.left_margin = Cm(2.3)
    section.right_margin = Cm(2.1)
    for style_name in ("Normal", "Body Text"):
        style = doc.styles[style_name]
        style.font.name = "Arial"
        style._element.rPr.rFonts.set(qn("w:eastAsia"), "Arial")
        style.font.size = Pt(10.5)
        style.paragraph_format.space_after = Pt(6)
        style.paragraph_format.line_spacing = 1.12
    for name, size, color in (("Title", 24, NAVY), ("Heading 1", 16, NAVY), ("Heading 2", 12, BLUE)):
        style = doc.styles[name]
        style.font.name = "Arial"
        style._element.rPr.rFonts.set(qn("w:eastAsia"), "Arial")
        style.font.size = Pt(size)
        style.font.bold = True
        style.font.color.rgb = RGBColor.from_string(color.lstrip("#"))
        style.paragraph_format.keep_with_next = True
    add_page_number(section.footer.paragraphs[0])

    cover = doc.add_paragraph()
    cover.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cover.paragraph_format.space_before = Pt(72)
    run = cover.add_run("SAMSUNG INNOVATION CAMPUS")
    run.bold = True
    run.font.name = "Arial"
    run.font.size = Pt(15)
    run.font.color.rgb = RGBColor.from_string(BLUE.lstrip("#"))
    cover2 = doc.add_paragraph()
    cover2.alignment = WD_ALIGN_PARAGRAPH.CENTER
    cover2.paragraph_format.space_before = Pt(48)
    r = cover2.add_run("BÁO CÁO ĐỒ ÁN BIG DATA")
    r.bold = True
    r.font.name = "Arial"
    r.font.size = Pt(25)
    r.font.color.rgb = RGBColor.from_string(NAVY.lstrip("#"))
    title = doc.add_paragraph()
    title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    title.paragraph_format.space_before = Pt(18)
    r = title.add_run("PHÂN TÍCH NHU CẦU VÀ CHẤT LƯỢNG\nDỮ LIỆU TAXI VÀNG NEW YORK\nBẰNG APACHE SPARK")
    r.bold = True
    r.font.name = "Arial"
    r.font.size = Pt(18)
    r.font.color.rgb = RGBColor.from_string(INK.lstrip("#"))
    subtitle = doc.add_paragraph()
    subtitle.alignment = WD_ALIGN_PARAGRAPH.CENTER
    subtitle.paragraph_format.space_before = Pt(24)
    r = subtitle.add_run("Analyzing NYC Yellow Taxi Demand and Data Quality with Apache Spark")
    r.italic = True
    r.font.name = "Arial"
    r.font.size = Pt(12)
    details = doc.add_paragraph()
    details.alignment = WD_ALIGN_PARAGRAPH.CENTER
    details.paragraph_format.space_before = Pt(66)
    details.add_run("Phạm vi dữ liệu: tháng 01–12 năm 2024\n")
    details.add_run("Đơn vị: Samsung Innovation Campus (SIC)\n")
    details.add_run("Nhóm / sinh viên: không có thông tin xác minh trong workspace\n")
    details.add_run(f"Ngày hoàn thiện tài liệu: {TODAY}")
    doc.add_page_break()

    for block in BLOCKS:
        kind = block["kind"]
        if kind == "heading":
            doc.add_heading(block["text"], level=block["level"])
        elif kind == "paragraph":
            para = doc.add_paragraph()
            para.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            add_docx_rich_text(para, block["text"])
        elif kind == "bullets":
            for item in block["items"]:
                para = doc.add_paragraph(style="List Bullet")
                para.paragraph_format.space_after = Pt(3)
                add_docx_rich_text(para, item)
        elif kind == "table":
            cap = doc.add_paragraph()
            cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
            cap.paragraph_format.keep_with_next = True
            run = cap.add_run(block["caption"])
            run.bold = True
            run.font.name = "Arial"
            run.font.size = Pt(9)
            data = [block["headers"], *block["rows"]]
            t = doc.add_table(rows=len(data), cols=len(block["headers"]))
            t.alignment = WD_TABLE_ALIGNMENT.CENTER
            t.style = "Table Grid"
            for ri, row in enumerate(data):
                for ci, value in enumerate(row):
                    cell = t.cell(ri, ci)
                    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                    set_cell_margins(cell)
                    if ri == 0:
                        set_cell_shading(cell, NAVY)
                    elif ri % 2 == 0:
                        set_cell_shading(cell, "F2F6F8")
                    para = cell.paragraphs[0]
                    para.paragraph_format.space_after = Pt(1)
                    para.paragraph_format.space_before = Pt(1)
                    para.alignment = WD_ALIGN_PARAGRAPH.LEFT
                    run = para.add_run(str(value))
                    run.font.name = "Arial"
                    run._element.rPr.rFonts.set(qn("w:eastAsia"), "Arial")
                    run.font.size = Pt(8.3)
                    run.bold = ri == 0
                    run.font.color.rgb = RGBColor(255, 255, 255) if ri == 0 else RGBColor.from_string(INK.lstrip("#"))
            doc.add_paragraph().paragraph_format.space_after = Pt(2)
        elif kind == "figure":
            path = Path(block["path"])
            if path.exists():
                image_para = doc.add_paragraph()
                image_para.alignment = WD_ALIGN_PARAGRAPH.CENTER
                image_para.paragraph_format.keep_with_next = True
                image_para.add_run().add_picture(str(path), width=Inches(6.0 if path.name.startswith("phase5_") else 6.1))
                cap = doc.add_paragraph()
                cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
                cap.paragraph_format.keep_with_next = True
                r = cap.add_run(block["caption"])
                r.bold = True
                r.font.size = Pt(9)
                source = doc.add_paragraph(block["source"])
                source.alignment = WD_ALIGN_PARAGRAPH.CENTER
                source.paragraph_format.space_after = Pt(6)
                for run in source.runs:
                    run.italic = True
                    run.font.size = Pt(8)
                    run.font.color.rgb = RGBColor.from_string(MUTED.lstrip("#"))
        elif kind == "pagebreak":
            doc.add_page_break()
    output = REPORTS / "bao_cao_ky_thuat_sic_nyc_taxi.docx"
    doc.save(output)
    return output


def paragraph_markup(text: str) -> str:
    escaped = escape(text)
    escaped = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", escaped)
    escaped = escaped.replace("\n", "<br/>")
    return escaped


def add_pdf_page(canvas_obj, doc_template) -> None:
    canvas_obj.saveState()
    width, _ = A4
    canvas_obj.setStrokeColor(colors.HexColor("#D7E0E5"))
    canvas_obj.line(2.2 * cm, 1.45 * cm, width - 2.1 * cm, 1.45 * cm)
    canvas_obj.setFont("Arial", 8)
    canvas_obj.setFillColor(colors.HexColor(MUTED))
    canvas_obj.drawString(2.2 * cm, 1.0 * cm, "SIC · Báo cáo kỹ thuật · NYC Yellow Taxi")
    canvas_obj.drawRightString(width - 2.1 * cm, 1.0 * cm, str(doc_template.page))
    canvas_obj.restoreState()


def make_pdf() -> Path:
    pdfmetrics.registerFont(TTFont("Arial", FONT_REGULAR))
    pdfmetrics.registerFont(TTFont("Arial-Bold", FONT_BOLD))
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="Cover", parent=styles["Title"], fontName="Arial-Bold", fontSize=22, leading=29, textColor=colors.HexColor(NAVY), alignment=TA_CENTER, spaceAfter=12))
    styles.add(ParagraphStyle(name="CoverSmall", parent=styles["Normal"], fontName="Arial", fontSize=12, leading=18, textColor=colors.HexColor(MUTED), alignment=TA_CENTER))
    styles.add(ParagraphStyle(name="H1vi", parent=styles["Heading1"], fontName="Arial-Bold", fontSize=15, leading=19, textColor=colors.HexColor(NAVY), spaceBefore=10, spaceAfter=7, keepWithNext=True))
    styles.add(ParagraphStyle(name="H2vi", parent=styles["Heading2"], fontName="Arial-Bold", fontSize=11.5, leading=15, textColor=colors.HexColor(BLUE), spaceBefore=7, spaceAfter=5, keepWithNext=True))
    styles.add(ParagraphStyle(name="Bodyvi", parent=styles["BodyText"], fontName="Arial", fontSize=9.4, leading=13.3, textColor=colors.HexColor(INK), alignment=4, spaceAfter=6))
    styles.add(ParagraphStyle(name="TableHeadervi", parent=styles["BodyText"], fontName="Arial-Bold", fontSize=8.2, leading=10.4, textColor=colors.white, spaceAfter=0))
    styles.add(ParagraphStyle(name="Bulletvi", parent=styles["BodyText"], fontName="Arial", fontSize=9.1, leading=12.4, leftIndent=12, firstLineIndent=-8, textColor=colors.HexColor(INK), spaceAfter=3))
    styles.add(ParagraphStyle(name="Captionvi", parent=styles["BodyText"], fontName="Arial-Bold", fontSize=8.5, leading=11, alignment=TA_CENTER, textColor=colors.HexColor(NAVY), spaceBefore=3, spaceAfter=2))
    styles.add(ParagraphStyle(name="Sourcevi", parent=styles["BodyText"], fontName="Arial", fontSize=7.6, leading=9.5, alignment=TA_CENTER, textColor=colors.HexColor(MUTED), spaceAfter=6))

    output = REPORTS / "bao_cao_ky_thuat_sic_nyc_taxi.pdf"
    doc_template = SimpleDocTemplate(
        str(output),
        pagesize=A4,
        rightMargin=2.1 * cm,
        leftMargin=2.3 * cm,
        topMargin=2.0 * cm,
        bottomMargin=1.9 * cm,
        title="Báo cáo kỹ thuật SIC — NYC Yellow Taxi",
        author="Samsung Innovation Campus project",
    )
    story = [
        Spacer(1, 5.4 * cm),
        Paragraph("SAMSUNG INNOVATION CAMPUS", styles["CoverSmall"]),
        Spacer(1, 1.4 * cm),
        Paragraph("BÁO CÁO ĐỒ ÁN BIG DATA", styles["Cover"]),
        Spacer(1, 0.6 * cm),
        Paragraph("PHÂN TÍCH NHU CẦU VÀ CHẤT LƯỢNG<br/>DỮ LIỆU TAXI VÀNG NEW YORK<br/>BẰNG APACHE SPARK", styles["Cover"]),
        Spacer(1, 0.4 * cm),
        Paragraph("<i>Analyzing NYC Yellow Taxi Demand and Data Quality with Apache Spark</i>", styles["CoverSmall"]),
        Spacer(1, 2.0 * cm),
        Paragraph(f"Phạm vi dữ liệu: tháng 01–12 năm 2024<br/>Đơn vị: Samsung Innovation Campus (SIC)<br/>Nhóm / sinh viên: không có thông tin xác minh trong workspace<br/>Ngày hoàn thiện: {TODAY}", styles["CoverSmall"]),
        PageBreak(),
    ]
    for block in BLOCKS:
        kind = block["kind"]
        if kind == "heading":
            story.append(Paragraph(escape(block["text"]), styles["H1vi" if block["level"] == 1 else "H2vi"]))
        elif kind == "paragraph":
            story.append(Paragraph(paragraph_markup(block["text"]), styles["Bodyvi"]))
        elif kind == "bullets":
            for item in block["items"]:
                story.append(Paragraph("• " + paragraph_markup(item), styles["Bulletvi"]))
        elif kind == "table":
            caption = Paragraph(escape(block["caption"]), styles["Captionvi"])
            rows = [[Paragraph(escape(str(x)), styles["TableHeadervi"]) for x in block["headers"]]]
            for row in block["rows"]:
                rows.append([Paragraph(escape(str(value)), styles["Bodyvi"]) for value in row])
            total_width = A4[0] - (2.1 + 2.3) * cm
            if block["widths"]:
                fractions = [float(x) / sum(block["widths"]) for x in block["widths"]]
                col_widths = [total_width * fraction for fraction in fractions]
            else:
                col_widths = [total_width / len(block["headers"])] * len(block["headers"])
            pdf_table = PdfTable(rows, colWidths=col_widths, repeatRows=1, hAlign="LEFT")
            pdf_table.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(NAVY)),
                        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                        ("FONTNAME", (0, 0), (-1, -1), "Arial"),
                        ("GRID", (0, 0), (-1, -1), 0.35, colors.HexColor("#C8D4DA")),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("LEFTPADDING", (0, 0), (-1, -1), 5),
                        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                        ("TOPPADDING", (0, 0), (-1, -1), 4),
                        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor(LIGHT)]),
                    ]
                )
            )
            story.append(KeepTogether([caption, pdf_table]))
            story.append(Spacer(1, 6))
        elif kind == "figure":
            image_path = Path(block["path"])
            if image_path.exists():
                max_width = A4[0] - 4.6 * cm
                max_height = 8.3 * cm if image_path.name.startswith("phase5_") else 7.8 * cm
                image = PdfImage(str(image_path))
                scale = min(max_width / image.imageWidth, max_height / image.imageHeight, 1.0)
                image.drawWidth = image.imageWidth * scale
                image.drawHeight = image.imageHeight * scale
                image.hAlign = "CENTER"
                story.append(image)
                story.append(Paragraph(escape(block["caption"]), styles["Captionvi"]))
                story.append(Paragraph(escape(block["source"]), styles["Sourcevi"]))
        elif kind == "pagebreak":
            story.append(PageBreak())
    doc_template.build(story, onFirstPage=add_pdf_page, onLaterPages=add_pdf_page)
    return output


def ppt_rgb(hex_color: str) -> PptRGBColor:
    value = hex_color.lstrip("#")
    return PptRGBColor(int(value[0:2], 16), int(value[2:4], 16), int(value[4:6], 16))


def add_shape_text(slide, x, y, w, h, text, size=18, color=INK, bold=False, align=PP_ALIGN.LEFT):
    box = slide.shapes.add_textbox(PptInches(x), PptInches(y), PptInches(w), PptInches(h))
    tf = box.text_frame
    tf.clear()
    tf.word_wrap = True
    tf.margin_left = PptInches(0.04)
    tf.margin_right = PptInches(0.04)
    tf.margin_top = PptInches(0.03)
    tf.margin_bottom = PptInches(0.03)
    for index, line in enumerate(text.split("\n")):
        para = tf.paragraphs[0] if index == 0 else tf.add_paragraph()
        para.text = line
        para.alignment = align
        para.font.name = "Arial"
        para.font.size = PptPt(size)
        para.font.bold = bold
        para.font.color.rgb = ppt_rgb(color)
    return box


def add_slide_base(prs, title, section="SIC · Big Data · NYC Yellow Taxi", dark=False):
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    bg = slide.background.fill
    bg.solid()
    bg.fore_color.rgb = ppt_rgb(NAVY if dark else WHITE)
    if not dark:
        band = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, 0, 0, prs.slide_width, PptInches(0.16))
        band.fill.solid()
        band.fill.fore_color.rgb = ppt_rgb(TEAL)
        band.line.fill.background()
        add_shape_text(slide, 0.55, 0.35, 12.1, 0.45, title, 23, NAVY, True)
        add_shape_text(slide, 0.58, 7.14, 11.7, 0.22, section, 8, MUTED)
        add_shape_text(slide, 12.45, 7.08, 0.35, 0.25, str(len(prs.slides)), 9, MUTED, align=PP_ALIGN.RIGHT)
    return slide


def add_card(slide, x, y, w, h, title, body, accent=TEAL, body_size=15):
    shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, PptInches(x), PptInches(y), PptInches(w), PptInches(h))
    shape.fill.solid()
    shape.fill.fore_color.rgb = ppt_rgb(LIGHT)
    shape.line.color.rgb = ppt_rgb("#DDE6EA")
    stripe = slide.shapes.add_shape(MSO_SHAPE.RECTANGLE, PptInches(x), PptInches(y), PptInches(0.08), PptInches(h))
    stripe.fill.solid()
    stripe.fill.fore_color.rgb = ppt_rgb(accent)
    stripe.line.fill.background()
    add_shape_text(slide, x + 0.2, y + 0.16, w - 0.35, 0.38, title, 13, NAVY, True)
    add_shape_text(slide, x + 0.2, y + 0.62, w - 0.35, h - 0.72, body, body_size, INK)
    return shape


def add_picture_fit(slide, path: Path, x: float, y: float, max_width: float, max_height: float):
    with Image.open(path) as image:
        image_width, image_height = image.size
    scale = min(max_width / image_width, max_height / image_height)
    return slide.shapes.add_picture(
        str(path),
        PptInches(x),
        PptInches(y),
        width=PptInches(image_width * scale),
        height=PptInches(image_height * scale),
    )


def add_bullet_list(slide, items, x=0.72, y=1.35, w=11.9, font=18, gap=0.72, color=INK):
    for index, item in enumerate(items):
        cy = y + index * gap
        dot = slide.shapes.add_shape(MSO_SHAPE.OVAL, PptInches(x), PptInches(cy + 0.12), PptInches(0.12), PptInches(0.12))
        dot.fill.solid()
        dot.fill.fore_color.rgb = ppt_rgb(TEAL)
        dot.line.fill.background()
        add_shape_text(slide, x + 0.25, cy, w - 0.25, gap - 0.06, item, font, color)


def make_pptx() -> Path:
    prs = Presentation()
    prs.slide_width = PptInches(13.333)
    prs.slide_height = PptInches(7.5)

    slide = add_slide_base(prs, "", dark=True)
    add_shape_text(slide, 0.8, 0.7, 11.6, 0.5, "SAMSUNG INNOVATION CAMPUS · ĐỒ ÁN BIG DATA", 15, "#9BD9D1", True)
    add_shape_text(slide, 0.8, 1.65, 11.8, 2.0, "PHÂN TÍCH NHU CẦU VÀ CHẤT LƯỢNG\nDỮ LIỆU TAXI VÀNG NEW YORK", 30, WHITE, True)
    add_shape_text(slide, 0.84, 3.85, 11.3, 0.8, "Bằng Apache Spark · Yellow Taxi 2024", 21, "#D7E5EB")
    add_shape_text(slide, 0.84, 5.65, 11.3, 0.7, f"41,169,720 dòng nguồn  |  {fmt_int(accepted)} accepted  |  Phase 1–5 đã kiểm chứng", 15, WHITE)
    add_shape_text(slide, 0.84, 6.9, 11.3, 0.25, f"SIC · {TODAY} · Thông tin nhóm không có trong evidence", 9, "#B8C7D0")

    slide = add_slide_base(prs, "Vấn đề và câu hỏi nghiên cứu")
    add_shape_text(slide, 0.75, 1.15, 11.7, 0.72, "Mục tiêu: biến dữ liệu chuyến taxi tháng thành aggregate có thể đối soát và trình bày.", 18, INK)
    add_card(slide, 0.8, 2.25, 3.75, 2.15, "NHU CẦU", "Thời gian pickup, weekday và zone nào có volume cao?", TEAL, 17)
    add_card(slide, 4.8, 2.25, 3.75, 2.15, "CHẤT LƯỢNG", "Bao nhiêu rows accepted/quarantine? Reason, flags, NULL ra sao?", ORANGE, 17)
    add_card(slide, 8.8, 2.25, 3.75, 2.15, "ENGINEERING", "Cùng aggregation chạy thế nào khi input tăng 1 → 12 tháng?", BLUE, 17)
    add_shape_text(slide, 0.9, 5.0, 11.7, 1.0, "Đây là phân tích mô tả và phép đo kỹ thuật; không dự báo, không suy luận nhân quả, không đại diện mọi chuyến đi tại NYC.", 17, NAVY, True, PP_ALIGN.CENTER)

    slide = add_slide_base(prs, "Dataset và phạm vi")
    add_card(slide, 0.75, 1.35, 2.9, 1.65, "12 FILES", "Tháng 01–12 / 2024\nParquet", TEAL, 17)
    add_card(slide, 3.85, 1.35, 2.9, 1.65, "41.17M", "dòng Yellow Taxi nguồn", BLUE, 17)
    add_card(slide, 6.95, 1.35, 2.9, 1.65, "19 CỘT", "schema tháng thống nhất", ORANGE, 17)
    add_card(slide, 10.05, 1.35, 2.55, 1.65, "265 ZONES", "lookup records", TEAL, 17)
    add_bullet_list(
        slide,
        [
            "Nguồn chính thức: NYC Taxi and Limousine Commission (TLC).",
            "Raw trip Parquet: 693,001,713 bytes; acquisition manifest có URL, HTTP status, size và SHA-256.",
            "TLC không bảo đảm accuracy; đây không phải toàn bộ trip/transport của NYC.",
            "License riêng cho các file tải trực tiếp: chưa được xác nhận; không redistribute raw.",
        ],
        y=3.45,
        gap=0.62,
        font=16,
    )

    slide = add_slide_base(prs, "Kiến trúc đã thực thi")
    nodes = [
        (0.65, 2.1, 2.0, 1.0, "TLC Parquet\n+ zone lookup", BLUE),
        (3.15, 2.1, 2.0, 1.0, "RAW\nbất biến", NAVY),
        (5.65, 2.1, 2.0, 1.0, "Spark local\nSilver", TEAL),
        (8.15, 2.1, 2.0, 1.0, "Gold\nParquet", ORANGE),
        (10.65, 2.1, 2.0, 1.0, "DuckDB\nStreamlit", BLUE),
    ]
    for x, y, w, hh, label, fill in nodes:
        shape = slide.shapes.add_shape(MSO_SHAPE.ROUNDED_RECTANGLE, PptInches(x), PptInches(y), PptInches(w), PptInches(hh))
        shape.fill.solid()
        shape.fill.fore_color.rgb = ppt_rgb(fill)
        shape.line.color.rgb = ppt_rgb(fill)
        tf = shape.text_frame
        tf.text = label
        tf.vertical_anchor = MSO_ANCHOR.MIDDLE
        for para in tf.paragraphs:
            para.alignment = PP_ALIGN.CENTER
            para.font.name = "Arial"
            para.font.size = PptPt(15)
            para.font.bold = True
            para.font.color.rgb = ppt_rgb(WHITE)
    for index in range(len(nodes) - 1):
        x1 = nodes[index][0] + nodes[index][2]
        x2 = nodes[index + 1][0]
        line = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, PptInches(x1 + 0.04), PptInches(2.6), PptInches(x2 - 0.08), PptInches(2.6))
        line.line.color.rgb = ppt_rgb(MUTED)
        line.line.width = PptPt(2)
        line.line.end_arrowhead = True
    add_shape_text(slide, 0.8, 3.75, 5.75, 1.25, "Silver\naccepted trips + rejected rows\nreason codes · anomaly flags · NULLs", 16, INK, False, PP_ALIGN.CENTER)
    add_shape_text(slide, 6.85, 3.75, 5.75, 1.25, "Gold\n3 demand aggregates + monthly quality summary\nDashboard chỉ đọc Gold (read-only)", 16, INK, False, PP_ALIGN.CENTER)
    add_shape_text(slide, 0.85, 5.8, 11.5, 0.55, "Spark local[4] · 4 CPU / 8 GiB   |   Dashboard 1 CPU / 2 GiB · localhost", 14, NAVY, True, PP_ALIGN.CENTER)

    slide = add_slide_base(prs, "Silver: làm sạch nhưng không che giấu")
    add_card(slide, 0.8, 1.35, 3.75, 1.45, "RAW", fmt_int(src_rows) + " rows", BLUE, 21)
    add_card(slide, 4.8, 1.35, 3.75, 1.45, "ACCEPTED", fmt_int(accepted), TEAL, 21)
    add_card(slide, 8.8, 1.35, 3.75, 1.45, "QUARANTINE", fmt_int(rejected), ORANGE, 21)
    add_picture_fit(slide, FIGURES_MAP["silver"], 1.0, 3.05, 7.0, 3.1)
    add_bullet_list(
        slide,
        [
            f"{fmt_int(reasons['NONPOSITIVE_TRIP_DURATION'])} duration ≤ 0",
            f"{fmt_int(reasons['PICKUP_OUTSIDE_SOURCE_MONTH'])} pickup lệch tháng nguồn",
            f"{fmt_int(reasons['DUPLICATE_EXACT'])} duplicate copies",
        ],
        x=8.5,
        y=3.2,
        w=4.2,
        gap=0.72,
        font=14,
    )
    add_shape_text(slide, 0.85, 6.35, 11.8, 0.45, "Raw = accepted + rejected. Optional NULL giữ nguyên; anomaly flags không tự loại accepted.", 13, NAVY, True, PP_ALIGN.CENTER)

    slide = add_slide_base(prs, "Gold: aggregate có grain rõ ràng")
    gold_cards = [
        ("Theo thời gian", "8,783 rows", "pickup date/hour/weekday", TEAL),
        ("Pickup zone", "1,061,640 rows", "time bucket + pickup zone", BLUE),
        ("Drop-off zone", "1,456,932 rows", "time bucket + drop-off zone", ORANGE),
        ("Quality summary", "231 rows", "month + category + code", NAVY),
    ]
    for i, (name, count, grain, accent) in enumerate(gold_cards):
        x = 0.75 + (i % 2) * 6.1
        y = 1.35 + (i // 2) * 1.55
        add_card(slide, x, y, 5.65, 1.25, name, f"{count} · {grain}", accent, 15)
    add_picture_fit(slide, FIGURES_MAP["gold"], 1.1, 4.65, 6.0, 2.15)
    add_shape_text(slide, 7.45, 4.85, 5.0, 1.3, "Lưu ý\nDrop-off được gom theo pickup time bucket — không phải thời điểm trả khách.\nKhông cộng chồng trip counts giữa các bảng.", 16, NAVY, True)

    slide = add_slide_base(prs, "Dashboard trên Gold thật")
    add_picture_fit(slide, SCREEN_OVERVIEW, 0.55, 1.15, 7.9, 5.4)
    add_card(slide, 8.9, 1.55, 3.75, 1.3, "KPI toàn năm", "41,155,786 accepted\nNguồn: demand_by_time", TEAL, 16)
    add_card(slide, 8.9, 3.1, 3.75, 1.3, "January smoke-check", "2,963,736 accepted\n888 rejected", BLUE, 16)
    add_card(slide, 8.9, 4.65, 3.75, 1.3, "Top pickup zone", "JFK Airport · Queens\n145,185 trips", ORANGE, 16)
    add_shape_text(slide, 0.75, 6.55, 11.8, 0.35, "Ảnh chụp từ Streamlit đang chạy; app chỉ đọc Gold Parquet, không đọc raw/Silver.", 12, MUTED)

    slide = add_slide_base(prs, "Quality dashboard: reasons, flags, NULLs")
    add_picture_fit(slide, SCREEN_QUALITY, 0.55, 1.2, 7.1, 5.65)
    add_bullet_list(
        slide,
        [
            "Accepted và rejected hiển thị riêng.",
            "Reason codes / anomaly flags có thể overlap.",
            "NULL được báo theo count/rate; không impute.",
            "Quality grain theo tháng; date filter không áp dụng.",
        ],
        x=8.0,
        y=1.55,
        w=4.7,
        gap=0.94,
        font=16,
    )

    slide = add_slide_base(prs, "Benchmark: cùng workload, bốn cửa sổ")
    add_bullet_list(
        slide,
        [
            "Input: Silver accepted đã có; không rerun ETL.",
            "Workload giống Gold-equivalent: ba demand aggregations.",
            "Cửa sổ: Jan · Jan–Mar · Jan–Jun · Jan–Dec 2024.",
            "3 repetitions/workload; một Spark/JVM session cho mỗi invocation.",
            "local[4], driver 4g, 8 shuffle partitions; 4 CPU / 8 GiB.",
            "Spark DataFrame DISK_ONLY/unpersist; OS page cache uncontrolled.",
        ],
        y=1.4,
        gap=0.72,
        font=16,
    )
    add_shape_text(slide, 0.85, 6.15, 11.7, 0.45, "Đo aggregation workload trên một máy — không phải distributed scaling.", 15, RED, True, PP_ALIGN.CENTER)

    slide = add_slide_base(prs, "Kết quả scaling · median thời gian")
    add_picture_fit(slide, FIGURES_MAP["scaling"], 0.75, 1.2, 7.2, 5.45)
    twelve = scaling_runs[-1]
    add_card(slide, 8.25, 1.55, 4.1, 1.2, "12 tháng", f"{fmt_int(twelve['input_rows'])} input rows", NAVY, 18)
    add_card(slide, 8.25, 3.0, 4.1, 1.2, "Median elapsed", f"{fmt_seconds(twelve['elapsed_wall_seconds']['median'])} giây", TEAL, 18)
    add_card(slide, 8.25, 4.45, 4.1, 1.2, "Lặp lại", "3 runs · range hiển thị trên chart", ORANGE, 15)
    add_shape_text(slide, 0.85, 6.35, 11.8, 0.35, "OS cache không kiểm soát; kết quả không khái quát sang cluster hoặc workload khác.", 12, MUTED, False, PP_ALIGN.CENTER)

    slide = add_slide_base(prs, "CSV vs Parquet · tháng 01/2024")
    add_picture_fit(slide, FIGURES_MAP["formats"], 0.7, 1.3, 8.0, 5.35)
    add_bullet_list(
        slide,
        [
            "Cùng 2,963,736 rows · 17 cột · 4 files.",
            f"Median read: {fmt_seconds(fmt_p['input_load_seconds']['median'])} s Parquet; {fmt_seconds(fmt_c['input_load_seconds']['median'])} s CSV.",
            f"Median workload: {fmt_seconds(fmt_p['elapsed_wall_seconds']['median'])} s; {fmt_seconds(fmt_c['elapsed_wall_seconds']['median'])} s.",
            "3/3 cặp aggregate output bằng nhau theo contract.",
            "CSV dùng explicit schema; inference tắt.",
        ],
        x=8.85,
        y=1.35,
        w=4.0,
        gap=0.86,
        font=14,
    )

    slide = add_slide_base(prs, "Kết quả chính: điều gì được chứng minh?")
    add_card(slide, 0.8, 1.35, 3.75, 2.0, "DATA QUALITY", f"{fmt_int(rejected)} rejected\n5 optional fields NULL ~9.94%\nKhông impute", ORANGE, 16)
    add_card(slide, 4.8, 1.35, 3.75, 2.0, "GOLD VALIDATION", "12/12 tháng\nSchema + totals/reasons/\nflags/NULLs kiểm tra", TEAL, 16)
    add_card(slide, 8.8, 1.35, 3.75, 2.0, "DASHBOARD", "HTTP 200\n4 Gold schemas\nfilters + empty state", BLUE, 16)
    add_shape_text(slide, 0.9, 4.15, 11.6, 1.0, "Kết luận mô tả: pipeline reconciles và trả aggregate có thể kiểm chứng. Không suy luận causality, dự báo, hay toàn bộ NYC travel.", 18, NAVY, True, PP_ALIGN.CENTER)
    add_shape_text(slide, 1.0, 5.8, 11.3, 0.45, "Test evidence: Phase 1 5/5 · Phase 2 7/7 · Phase 3 9/9 · Phase 4 18/18 · Phase 5 data tests 5/5.", 13, MUTED, False, PP_ALIGN.CENTER)

    slide = add_slide_base(prs, "Giới hạn và rủi ro")
    add_bullet_list(
        slide,
        [
            "Spark local single-machine; không có multi-node evidence.",
            "OS/page cache uncontrolled; ba repetitions không chuẩn hóa cold-cache.",
            "TLC submitted records, không bảo đảm độ chính xác; không đại diện mọi chuyến đi.",
            "License riêng của file direct download chưa xác nhận; không phân phối raw.",
            "tip_amount thiếu cash tips; totals không phải doanh thu kiểm toán.",
            "Không có OD-pair Gold; các ranking pickup/drop-off là riêng biệt.",
        ],
        y=1.3,
        gap=0.78,
        font=16,
    )

    slide = add_slide_base(prs, "Kết luận và hướng tiếp theo")
    add_shape_text(slide, 0.85, 1.35, 5.7, 0.5, "ĐÃ HOÀN THÀNH", 18, TEAL, True)
    add_bullet_list(
        slide,
        [
            "Raw → Silver → Gold → dashboard",
            "41.17M dòng được reconcile",
            "Controlled local experiments",
            "Evidence và deliverables tiếng Việt",
        ],
        x=0.9,
        y=2.0,
        w=5.8,
        gap=0.78,
        font=16,
    )
    add_shape_text(slide, 7.0, 1.35, 5.3, 0.5, "CÓ THỂ MỞ RỘNG", 18, BLUE, True)
    add_bullet_list(
        slide,
        [
            "Cluster benchmark nếu có môi trường phù hợp",
            "OD-pair dataset nếu được phê duyệt",
            "Browser E2E tests cho filter/dashboard",
            "Rà soát license trước khi chia sẻ",
        ],
        x=7.05,
        y=2.0,
        w=5.5,
        gap=0.78,
        font=16,
    )
    add_shape_text(slide, 0.9, 6.1, 11.7, 0.45, "Báo cáo/slide Phase 6 được tạo từ evidence thực; không chạy lại pipeline hoặc benchmark.", 14, NAVY, True, PP_ALIGN.CENTER)

    slide = add_slide_base(prs, "Nguồn và tài liệu")
    add_bullet_list(
        slide,
        [
            "[1] NYC TLC Trip Record Data · nyc.gov/site/tlc/about/tlc-trip-record-data.page (access 2026-11-23)",
            "[2] TLC Yellow Taxi Data Dictionary · PDF 2025-03-18",
            "[3] NYC.gov Terms of Use · nyc.gov/main/terms-of-use",
            "[4] Apache Spark 4.3.0 docs · spark.apache.org/docs/4.3.0/",
            "[5] Apache Parquet · parquet.apache.org/docs/",
            "[6] DuckDB Parquet · duckdb.org/docs/stable/data/parquet/overview",
            "[7] Streamlit · docs.streamlit.io · [8] Docker Compose · docs.docker.com/compose/",
        ],
        y=1.4,
        gap=0.66,
        font=15,
    )
    add_shape_text(slide, 0.8, 6.25, 11.8, 0.35, "Evidence đầy đủ: docs/TEST_REPORT.md và results/metrics/, results/logs/, results/screenshots/.", 11, MUTED)

    output = REPORTS / "presentation_sic_nyc_taxi.pptx"
    prs.save(output)
    return output


def wrap_pdf_text(text: str, font_name: str, font_size: int, width: float) -> list[str]:
    from reportlab.lib.utils import simpleSplit

    return simpleSplit(text, font_name, font_size, width)


def make_slides_pdf() -> Path:
    pdfmetrics.registerFont(TTFont("Arial", FONT_REGULAR))
    pdfmetrics.registerFont(TTFont("Arial-Bold", FONT_BOLD))
    width, height = landscape(A4)
    output = REPORTS / "presentation_sic_nyc_taxi.pdf"
    pdf = canvas.Canvas(str(output), pagesize=(width, height), pageCompression=1)
    pdf.setTitle("SIC presentation — NYC Yellow Taxi")
    pdf.setAuthor("Samsung Innovation Campus project")
    margin = 1.1 * cm
    body_width = width - 2 * margin

    slide_models = [
        {
            "title": "PHÂN TÍCH NHU CẦU VÀ CHẤT LƯỢNG DỮ LIỆU TAXI VÀNG NEW YORK",
            "subtitle": "Bằng Apache Spark · Yellow Taxi 2024",
            "bullets": [f"{fmt_int(src_rows)} dòng nguồn", f"{fmt_int(accepted)} accepted", "Phase 1–5 đã kiểm chứng"],
            "dark": True,
        },
        {
            "title": "Vấn đề và câu hỏi nghiên cứu",
            "bullets": ["Nhu cầu theo pickup time và zone?", "Reject reasons, anomaly flags, NULLs ra sao?", "Cùng workload thay đổi thế nào từ 1 đến 12 tháng?", "Mô tả/engineering; không dự báo hay causal inference."],
        },
        {
            "title": "Dataset và phạm vi",
            "bullets": ["12 Parquet files · 2024", f"{fmt_int(src_rows)} trip rows · schema 19 cột", "Lookup 265 zones", "TLC không bảo đảm accuracy; không đại diện mọi NYC travel; license direct file chưa xác nhận."],
        },
        {
            "title": "Kiến trúc đã thực thi",
            "flow": ["TLC Parquet", "Raw", "Spark local\nSilver", "Gold Parquet", "DuckDB\nStreamlit"],
            "note": "local[4] · Spark 4 CPU / 8 GiB · Dashboard 1 CPU / 2 GiB",
        },
        {
            "title": "Silver: đối soát năm 2024",
            "bullets": [f"Raw {fmt_int(src_rows)} = accepted {fmt_int(accepted)} + rejected {fmt_int(rejected)}", f"Reason: duration {fmt_int(reasons['NONPOSITIVE_TRIP_DURATION'])}; source month {fmt_int(reasons['PICKUP_OUTSIDE_SOURCE_MONTH'])}; duplicate {fmt_int(reasons['DUPLICATE_EXACT'])}", "NULL không impute; anomaly flags không tự loại accepted."],
            "image": FIGURES_MAP["silver"],
        },
        {
            "title": "Gold: aggregate với grain rõ",
            "bullets": ["8,783 theo pickup time", "1,061,640 theo pickup zone", "1,456,932 theo drop-off zone", "231 quality rows; drop-off vẫn theo pickup time bucket."],
            "image": FIGURES_MAP["gold"],
        },
        {
            "title": "Dashboard trên Gold thật",
            "bullets": ["KPI accepted toàn năm: 41,155,786", "January: 2,963,736 accepted / 888 rejected", "JFK Airport (Queens): 145,185 pickup trips"],
            "image": SCREEN_OVERVIEW,
        },
        {
            "title": "Quality view và overlap",
            "bullets": ["Reasons/flags có thể overlap; không cộng thành tổng records.", "NULL counts/rates giữ đúng contract; không impute.", "Quality grain tháng; date filter không áp dụng."],
            "image": SCREEN_QUALITY,
        },
        {
            "title": "Benchmark scaling",
            "bullets": ["Silver accepted, cùng 3 Gold-equivalent aggregates.", "Jan · Jan–Mar · Jan–Jun · Jan–Dec; 3 repetitions mỗi workload.", "OS page cache uncontrolled; Spark local single-machine."],
        },
        {
            "title": "Kết quả scaling",
            "image": FIGURES_MAP["scaling"],
            "bullets": [f"12 tháng: {fmt_int(scaling_runs[-1]['input_rows'])} rows", f"Median {fmt_seconds(scaling_runs[-1]['elapsed_wall_seconds']['median'])} s", "Không suy rộng thành distributed scaling."],
        },
        {
            "title": "CSV vs Parquet · Jan 2024",
            "image": FIGURES_MAP["formats"],
            "bullets": ["Cùng 2,963,736 rows · 17 cột.", "3/3 output pairs reconciled.", "CSV dùng explicit schema; không infer."],
        },
        {
            "title": "Kiểm thử và kết quả chính",
            "bullets": ["Silver reconciliation PASS; Gold 12/12 tháng validation.", "Phase 4: 18/18 tests; Phase 5 data tests: 5/5 PASS.", "Dashboard health HTTP 200; 18 pass + 5 skipped ở Spark regression."],
        },
        {
            "title": "Giới hạn và hướng tiếp theo",
            "bullets": ["Không có multi-node; OS cache uncontrolled.", "TLC provider-submitted, accuracy không được bảo đảm.", "License direct file chưa xác nhận; cash tips thiếu.", "OD-pair analysis chưa có; chỉ làm nếu được phê duyệt."],
        },
        {
            "title": "Kết luận",
            "bullets": ["Pipeline Raw → Silver → Gold → dashboard được kiểm chứng.", "Kết quả mô tả 2024 Yellow Taxi records, không dự báo.", "Nguồn: NYC TLC · Spark 4.3 · Parquet · DuckDB · Streamlit.", "Evidence: docs/TEST_REPORT.md và results/metrics/."],
        },
        {
            "title": "Nguồn và tài liệu",
            "bullets": [
                "[1] NYC TLC Trip Record Data · nyc.gov/site/tlc/about/tlc-trip-record-data.page · access 2026-11-23",
                "[2] TLC Yellow Taxi Data Dictionary · 2025-03-18",
                "[3] NYC.gov Terms of Use · nyc.gov/main/terms-of-use",
                "[4] Apache Spark 4.3.0 · spark.apache.org/docs/4.3.0/",
                "[5] Apache Parquet · parquet.apache.org/docs/",
                "[6] DuckDB Parquet · duckdb.org/docs/stable/data/parquet/overview",
                "[7] Streamlit · docs.streamlit.io · [8] Docker Compose · docs.docker.com/compose/",
            ],
        },
    ]

    def draw_text(text, x, y_top, max_width, font="Arial", size=16, leading=21, color=INK):
        pdf.setFont(font, size)
        pdf.setFillColor(colors.HexColor(color))
        lines = wrap_pdf_text(text, font, size, max_width)
        y = y_top
        for line in lines:
            pdf.drawString(x, y, line)
            y -= leading
        return y

    for index, model in enumerate(slide_models, start=1):
        dark = model.get("dark", False)
        pdf.setFillColor(colors.HexColor(NAVY if dark else WHITE))
        pdf.rect(0, 0, width, height, fill=1, stroke=0)
        if not dark:
            pdf.setFillColor(colors.HexColor(TEAL))
            pdf.rect(0, height - 0.20 * cm, width, 0.20 * cm, fill=1, stroke=0)
            draw_text(model["title"], margin, height - 1.35 * cm, body_width, "Arial-Bold", 21, 25, NAVY)
        else:
            draw_text("SAMSUNG INNOVATION CAMPUS · ĐỒ ÁN BIG DATA", margin, height - 2.0 * cm, body_width, "Arial-Bold", 14, 18, "#9BD9D1")
            draw_text(model["title"], margin, height - 4.5 * cm, body_width, "Arial-Bold", 25, 32, WHITE)
            draw_text(model["subtitle"], margin, height - 8.5 * cm, body_width, "Arial", 17, 22, "#D7E5EB")

        if model.get("flow"):
            flow = model["flow"]
            box_w = (body_width - 0.55 * cm * (len(flow) - 1)) / len(flow)
            y = height - 8.2 * cm
            for fi, label in enumerate(flow):
                x = margin + fi * (box_w + 0.55 * cm)
                pdf.setFillColor(colors.HexColor([BLUE, NAVY, TEAL, ORANGE, BLUE][fi]))
                pdf.roundRect(x, y, box_w, 1.45 * cm, 6, fill=1, stroke=0)
                pdf.setFillColor(colors.white)
                pdf.setFont("Arial-Bold", 12)
                pdf.drawCentredString(x + box_w / 2, y + 0.68 * cm, label.replace("\n", " / "))
                if fi < len(flow) - 1:
                    pdf.setFillColor(colors.HexColor(MUTED))
                    pdf.setFont("Arial-Bold", 18)
                    pdf.drawCentredString(x + box_w + 0.275 * cm, y + 0.65 * cm, "›")
            draw_text(model["note"], margin, y - 1.0 * cm, body_width, "Arial-Bold", 13, 17, NAVY)
        elif model.get("image"):
            img_path = Path(model["image"])
            image_x = margin
            image_y = 1.2 * cm
            image_w = body_width * (0.61 if model.get("bullets") else 0.93)
            image_h = 8.9 * cm
            from reportlab.lib.utils import ImageReader

            image_reader = ImageReader(str(img_path))
            iw, ih = image_reader.getSize()
            scale = min(image_w / iw, image_h / ih)
            dw, dh = iw * scale, ih * scale
            pdf.drawImage(image_reader, image_x, image_y + (image_h - dh) / 2, width=dw, height=dh, preserveAspectRatio=True, mask="auto")
            if model.get("bullets"):
                x = margin + body_width * 0.64
                y = height - 2.15 * cm
                for bullet in model["bullets"]:
                    pdf.setFillColor(colors.HexColor(TEAL))
                    pdf.circle(x + 0.06 * cm, y - 0.13 * cm, 0.055 * cm, fill=1, stroke=0)
                    y = draw_text(bullet, x + 0.25 * cm, y, body_width * 0.32, "Arial", 11, 15, INK) - 0.36 * cm
        elif model.get("bullets"):
            y = height - 2.0 * cm
            for bullet in model["bullets"]:
                pdf.setFillColor(colors.HexColor(TEAL))
                pdf.circle(margin + 0.06 * cm, y - 0.12 * cm, 0.06 * cm, fill=1, stroke=0)
                y = draw_text(bullet, margin + 0.28 * cm, y, body_width - 0.35 * cm, "Arial", 15, 20, INK) - 0.42 * cm

        pdf.setFillColor(colors.HexColor(MUTED if not dark else "#B8C7D0"))
        pdf.setFont("Arial", 8)
        pdf.drawString(margin, 0.6 * cm, f"SIC · NYC Yellow Taxi · {TODAY}")
        pdf.drawRightString(width - margin, 0.6 * cm, f"{index}/{len(slide_models)}")
        pdf.showPage()
    pdf.save()
    return output


def validate_outputs(outputs: dict[str, Path]) -> dict:
    from docx import Document as LoadDocument
    from pptx import Presentation as LoadPresentation
    import fitz

    report_doc = LoadDocument(str(outputs["docx"]))
    doc_text = "\n".join(p.text for p in report_doc.paragraphs)
    doc_text += "\n" + "\n".join(cell.text for table_obj in report_doc.tables for row in table_obj.rows for cell in row.cells)
    assert fmt_int(SILVER["accepted_rows"]) in doc_text
    assert "license riêng" in doc_text.lower()
    assert len(report_doc.inline_shapes) >= 6

    report_pdf = fitz.open(str(outputs["pdf"]))
    pdf_text = "\n".join(page.get_text() for page in report_pdf)
    assert len(report_pdf) >= 10
    assert "41.155.786" in pdf_text
    assert "license riêng" in pdf_text.lower() and "chưa được xác nhận" in pdf_text.lower()
    assert "pickup time bucket" in pdf_text

    prs = LoadPresentation(str(outputs["pptx"]))
    slide_texts = []
    for slide in prs.slides:
        for shape in slide.shapes:
            if shape.left < 0 or shape.top < 0 or shape.left + shape.width > prs.slide_width + 100 or shape.top + shape.height > prs.slide_height + 100:
                raise ValueError(f"Shape outside slide bounds: {shape.name}")
        slide_texts.append("\n".join(shape.text for shape in slide.shapes if shape.has_text_frame))
    assert 10 <= len(prs.slides) <= 15
    ppt_text = "\n".join(slide_texts)
    assert "41,169,720" in ppt_text and "local" in ppt_text.lower()
    assert sum(1 for slide in prs.slides for shape in slide.shapes if shape.shape_type == 13) >= 6

    slides_pdf = fitz.open(str(outputs["slides_pdf"]))
    slides_text = "\n".join(page.get_text() for page in slides_pdf)
    assert len(slides_pdf) == len(prs.slides)
    assert "OS page cache" in slides_text
    assert "41,155,786" in slides_text
    return {
        "docx_pages_not_native_rendered": True,
        "docx_paragraphs": len(report_doc.paragraphs),
        "docx_tables": len(report_doc.tables),
        "docx_images": len(report_doc.inline_shapes),
        "report_pdf_pages": len(report_pdf),
        "report_pdf_text_chars": len(pdf_text),
        "pptx_slides": len(prs.slides),
        "pptx_images": sum(1 for slide in prs.slides for shape in slide.shapes if shape.shape_type == 13),
        "pptx_all_shapes_within_slide": True,
        "slides_pdf_pages": len(slides_pdf),
        "all_key_claims_present": True,
        "pptx_native_render": "NOT RUN: no Office/LibreOffice renderer available",
    }


def main() -> None:
    REPORTS.mkdir(parents=True, exist_ok=True)
    outputs = {
        "docx": make_docx(),
        "pdf": make_pdf(),
        "pptx": make_pptx(),
        "slides_pdf": make_slides_pdf(),
    }
    validation = validate_outputs(outputs)
    validation["outputs_bytes"] = {key: value.stat().st_size for key, value in outputs.items()}
    validation["charts"] = {key: {"path": str(path.relative_to(ROOT)), "bytes": path.stat().st_size} for key, path in FIGURES_MAP.items()}
    validation["sources"] = [
        "results/metrics/phase2_silver_etl.json",
        "results/metrics/phase2_silver_validation.json",
        "results/metrics/phase3_gold_etl.json",
        "results/metrics/phase3_gold_validation.json",
        "results/metrics/phase4_scaling_experiment.json",
        "results/metrics/phase4_format_comparison.json",
        "results/screenshots/phase5_dashboard_overview.png",
        "results/screenshots/phase5_dashboard_quality.png",
    ]
    with (REPORTS / "phase6_artifact_validation.json").open("w", encoding="utf-8") as file:
        json.dump(validation, file, ensure_ascii=False, indent=2)
        file.write("\n")
    print(json.dumps(validation, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
