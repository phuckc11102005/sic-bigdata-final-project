"""Generate the Vietnamese SIC academic Big Data capstone report (DOCX + PDF)
following the formatting, structure, and depth conventions of the reference reports
in `references/`, grounded 100% in verified repository metrics and live screenshots.
"""

from __future__ import annotations

import json
import os
import re
from pathlib import Path
from xml.sax.saxutils import escape

import matplotlib

matplotlib.use("Agg")
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image
from docx import Document
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt, RGBColor
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_JUSTIFY, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import cm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    Image as PdfImage,
    KeepTogether,
    NextPageTemplate,
    PageBreak,
    PageTemplate,
    Paragraph,
    Spacer,
    Table as PdfTable,
    TableStyle,
)
from reportlab.platypus.tableofcontents import TableOfContents

ROOT = Path(__file__).resolve().parents[1]
REPORTS = Path(__file__).resolve().parent
FIGURES = REPORTS / "figures"
SCREENSHOTS = ROOT / "results" / "screenshots"

# Color palette — formal academic navy/slate
NAVY = "#162F4A"
BLUE = "#246B9A"
TEAL = "#1F8A80"
AMBER = "#D9822B"
CORAL = "#C04848"
INK = "#1C242B"
MUTED = "#556470"
LIGHT_BG = "#F4F7FA"
BORDER_HEX = "#BCC8D4"
WHITE = "#FFFFFF"

FONT_DIR = Path(os.environ.get("REPORT_FONT_DIR", "/fonts"))


def read_json(relative_path: str) -> dict:
    with (ROOT / relative_path).open(encoding="utf-8") as fh:
        return json.load(fh)


SILVER = read_json("results/metrics/phase2_silver_etl.json")
SILVER_VAL = read_json("results/metrics/phase2_silver_validation.json")
GOLD = read_json("results/metrics/phase3_gold_etl.json")
GOLD_VAL = read_json("results/metrics/phase3_gold_validation.json")
SCALING = read_json("results/metrics/phase4_scaling_experiment.json")
FORMATS = read_json("results/metrics/phase4_format_comparison.json")
ANALYTICS = read_json("results/metrics/gold_analytics_summary_2024.json")

assert SILVER["row_reconciliation_passed"] and SILVER["reject_reconciliation_passed"]
assert SILVER_VAL["matches_full_etl_metrics"]
assert GOLD_VAL["passed"] is True
assert SCALING["status"] == "PASS"
assert FORMATS["status"] == "PASS" and FORMATS["comparison"]["aggregation_equality_passed"]


def fmt_int(value: int | float) -> str:
    return f"{int(round(value)):,}".replace(",", ".")


def fmt_dec(value: float, digits: int = 2) -> str:
    s = f"{float(value):,.{digits}f}"
    return s.replace(",", "_").replace(".", ",").replace("_", ".")


def fmt_pct(ratio: float, digits: int = 2) -> str:
    return f"{fmt_dec(ratio * 100.0, digits)}%"


# ---------------------------------------------------------------------------
# 1. FIGURE GENERATION (High-DPI charts + system architecture diagram)
# ---------------------------------------------------------------------------


def _style_matplotlib() -> None:
    plt.rcParams.update(
        {
            "font.family": "DejaVu Sans",
            "font.size": 9.5,
            "axes.titlesize": 11.5,
            "axes.titleweight": "bold",
            "axes.labelsize": 9.5,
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


def generate_architecture_diagram(path: Path) -> None:
    fig, ax = plt.subplots(figsize=(11.2, 5.4))
    ax.set_xlim(0, 11.2)
    ax.set_ylim(0, 5.4)
    ax.axis("off")

    ax.text(
        5.6,
        5.12,
        "KIẾN TRÚC TỔNG THỂ VÀ LUỒNG XỬ LÝ DỮ LIỆU NYC YELLOW TAXI 2024",
        ha="center",
        va="center",
        fontsize=12.5,
        fontweight="bold",
        color=NAVY,
    )
    ax.text(
        5.6,
        4.80,
        "Docker Compose (2 service tách biệt tài nguyên) · Batch Pipeline trên Apache Spark local[4] · Serving bằng DuckDB & Streamlit",
        ha="center",
        va="center",
        fontsize=8.6,
        color=MUTED,
    )

    # Layer containers (background zones)
    zones = [
        (0.20, 0.95, 2.15, 3.55, "#EEF4F8", "#8BAAC2", "TẦNG 1: NGUỒN & RAW\n(Source-Aligned / Bronze)"),
        (2.60, 0.95, 2.75, 3.55, "#EDF7F6", "#66ADA6", "TẦNG 2: XỬ LÝ SILVER\n(Spark Container: 4 CPU / 8 GiB)"),
        (5.60, 0.95, 2.55, 3.55, "#FFF7EC", "#D9A05B", "TẦNG 3: PHÂN TÍCH GOLD\n(Aggregated Parquet)"),
        (8.40, 0.95, 2.60, 3.55, "#F3F0FA", "#8E7BB8", "TẦNG 4: PHỤC VỤ\n(Dashboard: 1 CPU / 2 GiB)"),
    ]
    for x, y, w, h, fc, ec, title in zones:
        rect = mpatches.FancyBboxPatch(
            (x, y),
            w,
            h,
            boxstyle="round,pad=0.06,rounding_size=0.14",
            facecolor=fc,
            edgecolor=ec,
            linewidth=1.4,
        )
        ax.add_patch(rect)
        ax.text(
            x + w / 2,
            y + h - 0.32,
            title,
            ha="center",
            va="center",
            fontsize=8.3,
            fontweight="bold",
            color=NAVY,
        )

    def draw_box(x: float, y: float, w: float, h: float, title: str, subtitle: str, fc: str = WHITE, ec: str = NAVY):
        box = mpatches.FancyBboxPatch(
            (x, y),
            w,
            h,
            boxstyle="round,pad=0.04,rounding_size=0.10",
            facecolor=fc,
            edgecolor=ec,
            linewidth=1.15,
        )
        ax.add_patch(box)
        ax.text(x + w / 2, y + h * 0.65, title, ha="center", va="center", fontsize=8.4, fontweight="bold", color=INK)
        ax.text(x + w / 2, y + h * 0.28, subtitle, ha="center", va="center", fontsize=7.3, color=MUTED)

    # Layer 1 boxes
    draw_box(0.35, 2.78, 1.85, 1.05, "NYC TLC 2024", "12 tệp Parquet\n41.169.720 dòng\n693,00 MB (19 cột)", ec=BLUE)
    draw_box(0.35, 1.25, 1.85, 1.05, "Taxi Zone Lookup", "1 tệp CSV (265 vùng)\nSHA-256 Manifest\nSpark Source Profile", ec=BLUE)

    # Layer 2 boxes
    draw_box(2.78, 2.95, 2.38, 0.90, "PySpark 4.3.0 Silver ETL", "Chuẩn hóa 30 cột · Join Zone\nKiểm tra & khử trùng lặp\nStaging/Overwrite theo tháng", fc="#FFFFFF", ec=TEAL)
    draw_box(2.78, 1.98, 2.38, 0.72, "Silver Accepted Parquet", "41.155.786 dòng (99,966%)\n1,09 GB · 5 anomaly flags", fc="#E2F4F2", ec=TEAL)
    draw_box(2.78, 1.12, 2.38, 0.68, "Silver Quarantine (Rejected)", "13.934 dòng (0,034%)\n1,08 MB · lưu đầy đủ mã lỗi", fc="#FDEEEB", ec=CORAL)

    # Layer 3 boxes
    draw_box(5.78, 2.95, 2.18, 0.90, "PySpark Gold ETL & Validation", "Chỉ đọc Silver Parquet\nRollback an toàn khi lỗi\nĐọc lại xác thực 12/12 tháng", fc=WHITE, ec=AMBER)
    draw_box(5.78, 1.98, 2.18, 0.76, "3 Bảng Demand Gold", "time (8.783) · pickup (1,06M)\ndropoff (1,46M) · 104,3 MB", fc="#FFFDF8", ec=AMBER)
    draw_box(5.78, 1.12, 2.18, 0.68, "quality_summary", "231 dòng · grain tháng\nReasons, Flags & NULLs", fc="#FFFDF8", ec=AMBER)

    # Layer 4 boxes
    draw_box(8.58, 2.75, 2.22, 1.05, "DuckDB In-Process", "Mount data/gold Read-Only\nKiểm tra schema trước truy vấn\nSQL trực tiếp trên Parquet", fc=WHITE, ec="#635199")
    draw_box(8.58, 1.25, 2.22, 1.05, "Streamlit Dashboard", "3 tab tiếng Việt (port 8501)\nCache TTL 300s · Top 20\nKhông đọc dữ liệu trip thô", fc=WHITE, ec="#635199")

    # Bottom evidence bar
    ev = mpatches.FancyBboxPatch(
        (0.20, 0.16),
        10.80,
        0.55,
        boxstyle="round,pad=0.04,rounding_size=0.08",
        facecolor="#F6F8FA",
        edgecolor="#B0BEC5",
        linewidth=1.0,
        linestyle="--",
    )
    ax.add_patch(ev)
    ax.text(
        5.6,
        0.43,
        "Bằng chứng & Kiểm thử tái lập: Manifest SHA-256 · Logs & JSON Metrics (results/) · Unit/Regression Tests (18 Spark + 5 Dashboard PASS) · Phase 4 Benchmarks",
        ha="center",
        va="center",
        fontsize=8.0,
        color=NAVY,
        fontweight="bold",
    )

    arrow_kw = dict(arrowstyle="-|>", color=NAVY, lw=1.4, mutation_scale=12)
    # Arrows Layer 1 -> Layer 2
    ax.annotate("", xy=(2.76, 3.45), xytext=(2.22, 3.30), arrowprops=arrow_kw)
    ax.annotate("", xy=(2.76, 3.25), xytext=(2.22, 1.85), arrowprops=dict(arrowstyle="-|>", color=BLUE, lw=1.2, ls="--", mutation_scale=11))
    # Inside Layer 2
    ax.annotate("", xy=(3.97, 2.72), xytext=(3.97, 2.93), arrowprops=dict(arrowstyle="-|>", color=TEAL, lw=1.3, mutation_scale=11))
    ax.annotate("", xy=(3.97, 1.82), xytext=(3.97, 1.96), arrowprops=dict(arrowstyle="-|>", color=CORAL, lw=1.1, ls=":", mutation_scale=10))
    # Layer 2 -> Layer 3
    ax.annotate("", xy=(5.76, 3.38), xytext=(5.18, 2.38), arrowprops=arrow_kw)
    ax.annotate("", xy=(5.76, 3.20), xytext=(5.18, 1.48), arrowprops=dict(arrowstyle="-|>", color=CORAL, lw=1.1, ls="--", mutation_scale=11))
    # Inside Layer 3
    ax.annotate("", xy=(6.87, 2.76), xytext=(6.87, 2.93), arrowprops=dict(arrowstyle="-|>", color=AMBER, lw=1.3, mutation_scale=11))
    ax.annotate("", xy=(6.87, 1.82), xytext=(6.87, 1.96), arrowprops=dict(arrowstyle="-|>", color=AMBER, lw=1.1, ls=":", mutation_scale=10))
    # Layer 3 -> Layer 4
    ax.annotate("", xy=(8.56, 3.30), xytext=(7.98, 2.38), arrowprops=arrow_kw)
    ax.annotate("", xy=(8.56, 3.12), xytext=(7.98, 1.50), arrowprops=dict(arrowstyle="-|>", color="#635199", lw=1.2, ls="--", mutation_scale=11))
    # Inside Layer 4
    ax.annotate("", xy=(9.69, 2.32), xytext=(9.69, 2.73), arrowprops=dict(arrowstyle="-|>", color="#635199", lw=1.4, mutation_scale=12))

    fig.tight_layout(pad=0.3)
    fig.savefig(path, dpi=240, bbox_inches="tight")
    plt.close(fig)


def make_all_figures() -> dict[str, Path]:
    FIGURES.mkdir(parents=True, exist_ok=True)
    _style_matplotlib()
    figs: dict[str, Path] = {}

    # Fig 2.1: System Architecture
    figs["fig_2_1"] = FIGURES / "fig_2_1_architecture.png"
    generate_architecture_diagram(figs["fig_2_1"])

    # Fig 4.1: Silver reconciliation + monthly NULL rate trend
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.6, 3.9), gridspec_kw={"width_ratios": [1.0, 1.35]})
    cats = ["Nguồn Raw", "Silver Accepted", "Silver Quarantine"]
    vals = [SILVER["source_rows"] / 1e6, SILVER["accepted_rows"] / 1e6, SILVER["rejected_rows"] / 1e6]
    exact = [fmt_int(SILVER["source_rows"]), fmt_int(SILVER["accepted_rows"]), fmt_int(SILVER["rejected_rows"])]
    bars = ax1.bar(cats, vals, color=[BLUE, TEAL, CORAL], width=0.56, zorder=3)
    for bar, lbl in zip(bars, exact):
        ax1.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.9, lbl, ha="center", va="bottom", fontsize=8.3, fontweight="bold")
    ax1.set_ylabel("Triệu bản ghi")
    ax1.set_title("Đối soát Raw → Silver năm 2024")
    ax1.set_ylim(0, 48.5)
    ax1.grid(axis="y", color="#E5ECEF", linewidth=0.8, zorder=0)
    ax1.spines[["top", "right"]].set_visible(False)

    null_by_month = [
        (r["source_month"], r["record_rate"] * 100.0)
        for r in ANALYTICS["monthly_quality"]
        if r["quality_category"] == "accepted_null_values"
    ]
    m_nums = [m for m, _ in null_by_month]
    m_rates = [v for _, v in null_by_month]
    ax2.plot(m_nums, m_rates, marker="o", color=AMBER, linewidth=2.2, markersize=5.5, zorder=4)
    ax2.fill_between(m_nums, m_rates, color=AMBER, alpha=0.14, zorder=2)
    ax2.axhline(9.937, color=NAVY, linestyle="--", linewidth=1.1, label="Trung bình cả năm (9,94%)")
    for m, v in zip(m_nums, m_rates):
        if m in (1, 3, 8, 9, 12):
            ax2.annotate(f"{v:.1f}%", (m, v), textcoords="offset points", xytext=(0, 7), ha="center", fontsize=8, fontweight="bold", color=INK)
    ax2.set_xticks(m_nums)
    ax2.set_xticklabels([f"T{m}" for m in m_nums])
    ax2.set_ylabel("Tỷ lệ NULL (%)")
    ax2.set_title("Tỷ lệ NULL của 5 trường tùy chọn theo tháng")
    ax2.set_ylim(0, 16.0)
    ax2.legend(frameon=False, fontsize=8.3, loc="lower right")
    ax2.grid(axis="y", color="#E5ECEF", linewidth=0.8, zorder=0)
    ax2.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    figs["fig_4_1"] = FIGURES / "fig_4_1_quality_monthly.png"
    fig.savefig(figs["fig_4_1"], dpi=220, bbox_inches="tight")
    plt.close(fig)

    # Fig 4.2: Gold dataset row counts (log scale)
    output_rows = GOLD["output_rows"]
    gold_keys = ["demand_by_dropoff_zone", "demand_by_pickup_zone", "demand_by_time", "quality_summary"]
    gold_labels = ["demand_by_dropoff_zone\n(Theo điểm trả)", "demand_by_pickup_zone\n(Theo điểm đón)", "demand_by_time\n(Theo thời gian)", "quality_summary\n(Tổng hợp chất lượng)"]
    gold_vals = [output_rows[k] for k in gold_keys]
    fig, ax = plt.subplots(figsize=(8.6, 3.6))
    bars = ax.barh(gold_labels[::-1], gold_vals[::-1], color=[AMBER, TEAL, BLUE, NAVY], height=0.56, zorder=3)
    ax.set_xscale("log")
    ax.set_xlim(100, 1e7)
    ax.set_xlabel("Số hàng Parquet (thang logarit)")
    ax.set_title("Quy mô số hàng của bốn tập dữ liệu tầng Gold (khác grain)")
    ax.grid(axis="x", color="#E5ECEF", linewidth=0.8, zorder=0)
    ax.spines[["top", "right"]].set_visible(False)
    for bar, v in zip(bars, gold_vals[::-1]):
        ax.text(v * 1.15, bar.get_y() + bar.get_height() / 2, f"{fmt_int(v)} hàng", va="center", fontsize=8.6, fontweight="bold")
    fig.tight_layout()
    figs["fig_4_2"] = FIGURES / "fig_4_2_gold_datasets.png"
    fig.savefig(figs["fig_4_2"], dpi=220, bbox_inches="tight")
    plt.close(fig)

    # Fig 4.3: Monthly demand 2024 (bar + avg trips/day line)
    monthly = ANALYTICS["monthly"]
    m_labels = [f"T{r['source_month']:02d}" for r in monthly]
    m_trips = [r["trips"] / 1e6 for r in monthly]
    m_daily = [r["avg_trips_per_day"] / 1e3 for r in monthly]
    fig, ax1 = plt.subplots(figsize=(9.2, 4.0))
    x = np.arange(len(m_labels))
    bar_colors = [NAVY if r["source_month"] == 10 else (CORAL if r["source_month"] in (1, 8) else BLUE) for r in monthly]
    bars = ax1.bar(x, m_trips, color=bar_colors, width=0.60, zorder=3, label="Tổng số chuyến (triệu)")
    for xi, v in zip(x, m_trips):
        ax1.text(xi, v + 0.06, f"{v:.2f}M", ha="center", va="bottom", fontsize=7.8, fontweight="bold")
    ax1.set_xticks(x)
    ax1.set_xticklabels(m_labels)
    ax1.set_ylabel("Tổng số chuyến (triệu chuyến)", color=NAVY)
    ax1.set_ylim(0, 4.55)
    ax1.grid(axis="y", color="#E5ECEF", linewidth=0.8, zorder=0)
    ax1.spines[["top"]].set_visible(False)

    ax2 = ax1.twinx()
    ax2.plot(x, m_daily, color=AMBER, marker="o", linewidth=2.0, markersize=5, label="TB chuyến/ngày (nghìn)", zorder=5)
    ax2.set_ylabel("Trung bình chuyến/ngày (nghìn)", color=AMBER)
    ax2.set_ylim(60, 145)
    ax2.spines[["top"]].set_visible(False)

    ax1.set_title("Biến động nhu cầu NYC Yellow Taxi theo 12 tháng năm 2024")
    h1, l1 = ax1.get_legend_handles_labels()
    h2, l2 = ax2.get_legend_handles_labels()
    ax1.legend(h1 + h2, l1 + l2, loc="upper left", frameon=False, fontsize=8.4)
    fig.tight_layout()
    figs["fig_4_3"] = FIGURES / "fig_4_3_monthly_demand.png"
    fig.savefig(figs["fig_4_3"], dpi=220, bbox_inches="tight")
    plt.close(fig)

    # Fig 4.4: Hourly & Weekday demand
    hourly = ANALYTICS["hourly"]
    weekday = ANALYTICS["weekday"]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.6, 3.9), gridspec_kw={"width_ratios": [1.45, 1.0]})
    hrs = [r["pickup_hour"] for r in hourly]
    htrips = [r["trips"] / 1e6 for r in hourly]
    hcolors = [NAVY if h == 18 else (CORAL if h == 4 else BLUE) for h in hrs]
    ax1.bar(hrs, htrips, color=hcolors, width=0.72, zorder=3)
    ax1.annotate("Đỉnh 18h\n2,95M", xy=(18, htrips[18]), xytext=(14.5, 3.12), arrowprops=dict(arrowstyle="->", color=NAVY), fontsize=8.2, fontweight="bold", color=NAVY)
    ax1.annotate("Thấp nhất 04h\n0,24M", xy=(4, htrips[4]), xytext=(1.5, 1.15), arrowprops=dict(arrowstyle="->", color=CORAL), fontsize=8.0, fontweight="bold", color=CORAL)
    ax1.set_xticks(range(0, 24, 2))
    ax1.set_xlabel("Khung giờ đón khách (0–23h)")
    ax1.set_ylabel("Triệu chuyến")
    ax1.set_ylim(0, 3.55)
    ax1.set_title("Phân bố nhu cầu theo giờ trong ngày")
    ax1.grid(axis="y", color="#E5ECEF", linewidth=0.8, zorder=0)
    ax1.spines[["top", "right"]].set_visible(False)

    # Reorder Mon -> Sun (Spark: 2=Mon..7=Sat, 1=Sun)
    order = [2, 3, 4, 5, 6, 7, 1]
    w_map = {r["pickup_weekday"]: r for r in weekday}
    w_labels = ["T2", "T3", "T4", "T5", "T6", "T7", "CN"]
    w_vals = [w_map[k]["trips"] / 1e6 for k in order]
    w_cols = [NAVY if k == 5 else (TEAL if k == 7 else BLUE) for k in order]
    wbars = ax2.bar(w_labels, w_vals, color=w_cols, width=0.58, zorder=3)
    for b, v in zip(wbars, w_vals):
        ax2.text(b.get_x() + b.get_width() / 2, v + 0.10, f"{v:.2f}M", ha="center", va="bottom", fontsize=7.9, fontweight="bold")
    ax2.set_xlabel("Thứ trong tuần")
    ax2.set_ylabel("Triệu chuyến")
    ax2.set_ylim(0, 7.4)
    ax2.set_title("Phân bố nhu cầu theo thứ trong tuần")
    ax2.grid(axis="y", color="#E5ECEF", linewidth=0.8, zorder=0)
    ax2.spines[["top", "right"]].set_visible(False)
    fig.tight_layout()
    figs["fig_4_4"] = FIGURES / "fig_4_4_hourly_weekday.png"
    fig.savefig(figs["fig_4_4"], dpi=220, bbox_inches="tight")
    plt.close(fig)

    # Fig 4.5: Top 10 Pickup vs Top 10 Dropoff Zones
    pu10 = ANALYTICS["top_pickup_zones"][:10][::-1]
    do10 = ANALYTICS["top_dropoff_zones"][:10][::-1]
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.0, 4.4))
    pu_names = [f"{r['pickup_zone_name']} ({'QNS' if r['pickup_borough']=='Queens' else 'MHT'})" for r in pu10]
    pu_vals = [r["trips"] / 1e6 for r in pu10]
    pu_cols = [AMBER if r["pickup_borough"] == "Queens" else BLUE for r in pu10]
    bars1 = ax1.barh(pu_names, pu_vals, color=pu_cols, height=0.64, zorder=3)
    for b, v in zip(bars1, pu_vals):
        ax1.text(v + 0.03, b.get_y() + b.get_height() / 2, f"{v:.2f}M", va="center", fontsize=7.8, fontweight="bold")
    ax1.set_xlim(0, 2.42)
    ax1.set_xlabel("Triệu chuyến")
    ax1.set_title("Top 10 khu vực đón khách (Pickup)")
    ax1.grid(axis="x", color="#E5ECEF", linewidth=0.8, zorder=0)
    ax1.spines[["top", "right"]].set_visible(False)

    do_names = [f"{r['dropoff_zone_name']} (MHT)" for r in do10]
    do_vals = [r["trips"] / 1e6 for r in do10]
    bars2 = ax2.barh(do_names, do_vals, color=TEAL, height=0.64, zorder=3)
    for b, v in zip(bars2, do_vals):
        ax2.text(v + 0.03, b.get_y() + b.get_height() / 2, f"{v:.2f}M", va="center", fontsize=7.8, fontweight="bold")
    ax2.set_xlim(0, 2.25)
    ax2.set_xlabel("Triệu chuyến")
    ax2.set_title("Top 10 khu vực trả khách (Drop-off)")
    ax2.grid(axis="x", color="#E5ECEF", linewidth=0.8, zorder=0)
    ax2.spines[["top", "right"]].set_visible(False)
    fig.text(0.01, 0.005, "Chú thích: MHT = Manhattan, QNS = Queens (màu cam biểu thị 2 sân bay JFK và LaGuardia).", fontsize=8, color=MUTED)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    figs["fig_4_5"] = FIGURES / "fig_4_5_top_zones.png"
    fig.savefig(figs["fig_4_5"], dpi=220, bbox_inches="tight")
    plt.close(fig)

    # Fig 4.6: Scaling Benchmark
    scaling_runs = SCALING["workload_summaries"]
    wlabels = ["1 tháng\n(2,96M dòng)", "3 tháng\n(9,55M dòng)", "6 tháng\n(20,33M dòng)", "12 tháng\n(41,16M dòng)"]
    medians = [r["elapsed_wall_seconds"]["median"] for r in scaling_runs]
    lo = [m - r["elapsed_wall_seconds"]["min"] for m, r in zip(medians, scaling_runs)]
    hi = [r["elapsed_wall_seconds"]["max"] - m for m, r in zip(medians, scaling_runs)]
    fig, ax = plt.subplots(figsize=(8.6, 3.9))
    ax.bar(wlabels, medians, color=[TEAL, BLUE, BLUE, NAVY], width=0.56, zorder=3)
    ax.errorbar(wlabels, medians, yerr=[lo, hi], fmt="none", ecolor=INK, capsize=4.5, lw=1.3, zorder=4)
    for idx, (m, u) in enumerate(zip(medians, hi)):
        ax.text(idx, m + u + 3.2, f"{fmt_dec(m, 3)} s", ha="center", va="bottom", fontsize=8.6, fontweight="bold")
    ax.set_ylabel("Thời gian thực thi wall-clock (giây)")
    ax.set_title("Thí nghiệm mở rộng khối lượng trên Spark local[4] (3 lần lặp/cửa sổ)")
    ax.set_ylim(0, max(r["elapsed_wall_seconds"]["max"] for r in scaling_runs) * 1.22)
    ax.grid(axis="y", color="#E5ECEF", linewidth=0.8, zorder=0)
    ax.spines[["top", "right"]].set_visible(False)
    fig.text(0.01, 0.01, "Cột biểu thị giá trị trung vị (median); thanh sai số biểu thị biên độ min–max. OS page cache không kiểm soát.", fontsize=7.9, color=MUTED)
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    figs["fig_4_6"] = FIGURES / "fig_4_6_scaling_benchmark.png"
    fig.savefig(figs["fig_4_6"], dpi=220, bbox_inches="tight")
    plt.close(fig)

    # Fig 4.7: Parquet vs CSV comparison
    fp = FORMATS["format_summaries"]["parquet"]
    fc = FORMATS["format_summaries"]["csv"]
    fig, axes = plt.subplots(1, 3, figsize=(10.2, 3.7))
    panels = [
        ("Dung lượng input (MB)", [fp["input_bytes"] / 1e6, fc["input_bytes"] / 1e6], "MB thập phân", 2),
        ("Thời gian đọc median (giây)", [fp["input_load_seconds"]["median"], fc["input_load_seconds"]["median"]], "giây", 3),
        ("Tổng workload median (giây)", [fp["elapsed_wall_seconds"]["median"], fc["elapsed_wall_seconds"]["median"]], "giây", 3),
    ]
    for ax, (title, values, unit, decs) in zip(axes, panels):
        bars = ax.bar(["Parquet", "CSV"], values, color=[TEAL, AMBER], width=0.54, zorder=3)
        ax.set_title(title, fontsize=10.2)
        ax.set_ylabel(unit, fontsize=8.5)
        ax.set_ylim(0, max(values) * 1.24)
        ax.grid(axis="y", color="#E5ECEF", linewidth=0.8, zorder=0)
        ax.spines[["top", "right"]].set_visible(False)
        for b, v in zip(bars, values):
            ax.text(b.get_x() + b.get_width() / 2, v + max(values) * 0.03, fmt_dec(v, decs), ha="center", va="bottom", fontsize=8.4, fontweight="bold")
    fig.suptitle("So sánh định dạng Projected Parquet và CSV trên tháng 01/2024 (17 cột, 2,96 triệu dòng)", fontsize=11.5, fontweight="bold", color=NAVY)
    fig.text(0.01, 0.01, "3 cặp lần lặp; CSV sử dụng schema tường minh (tắt inferSchema). Thời gian chuẩn bị input (23,689 s) và khởi động Spark (5,239 s) tách riêng.", fontsize=7.8, color=MUTED)
    fig.tight_layout(rect=(0, 0.06, 1, 0.92))
    figs["fig_4_7"] = FIGURES / "fig_4_7_parquet_vs_csv.png"
    fig.savefig(figs["fig_4_7"], dpi=220, bbox_inches="tight")
    plt.close(fig)

    # Live dashboard screenshots (verified 1440x900)
    figs["fig_4_8"] = SCREENSHOTS / "dashboard_live_overview.png"
    figs["fig_4_9"] = SCREENSHOTS / "dashboard_live_zones.png"
    figs["fig_4_10"] = SCREENSHOTS / "dashboard_live_quality.png"
    figs["fig_4_11"] = SCREENSHOTS / "dashboard_live_quality_detail.png"
    for k in ("fig_4_8", "fig_4_9", "fig_4_10", "fig_4_11"):
        assert figs[k].is_file(), f"Missing live screenshot: {figs[k]}"

    return figs


# ---------------------------------------------------------------------------
# 2. STRUCTURED REPORT CONTENT (Shared source for DOCX & PDF)
# ---------------------------------------------------------------------------


def build_report_model(figs: dict[str, Path]) -> dict:
    """Build structured sections so DOCX and PDF remain 100% consistent."""
    overall = ANALYTICS["overall"]
    monthly = ANALYTICS["monthly"]
    pu_b = ANALYTICS["pickup_boroughs"]
    do_b = ANALYTICS["dropoff_boroughs"]
    pu10 = ANALYTICS["top_pickup_zones"][:10]
    reasons = SILVER["reject_counts_by_reason"]
    flags = SILVER["accepted_quality_flag_counts"]
    gold_rows = GOLD["output_rows"]
    gold_bytes = GOLD["output_bytes"]
    scaling_runs = SCALING["workload_summaries"]
    fp = FORMATS["format_summaries"]["parquet"]
    fc = FORMATS["format_summaries"]["csv"]

    do_b_map = {r["borough"]: r["trips"] for r in do_b}
    total_acc = SILVER["accepted_rows"]

    # Abbreviations table
    abbreviations = [
        ["AQE", "Adaptive Query Execution", "Cơ chế tối ưu hóa kế hoạch truy vấn thích ứng trong Spark SQL"],
        ["CSV", "Comma-Separated Values", "Định dạng tệp văn bản hướng dòng phân cách bằng dấu phẩy"],
        ["DAG", "Directed Acyclic Graph", "Đồ thị có hướng không chu trình mô tả chuỗi biến đổi của Spark"],
        ["ETL", "Extract – Transform – Load", "Quy trình trích xuất, biến đổi và nạp dữ liệu"],
        ["I/O", "Input / Output", "Thao tác đọc/ghi giữa bộ nhớ và thiết bị lưu trữ"],
        ["JVM", "Java Virtual Machine", "Máy ảo Java thực thi nhân tính toán Apache Spark"],
        ["KPI", "Key Performance Indicator", "Chỉ số đo lường hiệu suất cốt lõi trên bảng điều khiển"],
        ["NULL", "Null Value", "Giá trị khuyết/không xác định trong dữ liệu"],
        ["OD", "Origin – Destination", "Cặp điểm đón – điểm trả khách"],
        ["OLAP", "Online Analytical Processing", "Xử lý phân tích trực tuyến trên dữ liệu tổng hợp"],
        ["OS", "Operating System", "Hệ điều hành (Windows 11 / nhân Linux WSL2)"],
        ["RDD", "Resilient Distributed Dataset", "Tập dữ liệu phân tán có khả năng chịu lỗi của Spark"],
        ["RQ", "Research Question", "Câu hỏi nghiên cứu của đồ án"],
        ["SHA-256", "Secure Hash Algorithm 256-bit", "Hàm băm mật mã dùng để kiểm chứng tính toàn vẹn tệp nguồn"],
        ["SIC", "Samsung Innovation Campus", "Chương trình đào tạo công nghệ của Samsung"],
        ["SQL", "Structured Query Language", "Ngôn ngữ truy vấn dữ liệu có cấu trúc"],
        ["TLC", "Taxi and Limousine Commission", "Ủy ban Taxi và Xe Limousine thành phố New York"],
        ["TTL", "Time To Live", "Thời gian tồn tại của bộ đệm dữ liệu trên giao diện"],
    ]

    blocks: list[dict] = []

    def pagebreak() -> None:
        blocks.append({"kind": "pagebreak"})

    def h1(text: str, new_page: bool = True, toc: bool = True) -> None:
        if new_page:
            pagebreak()
        blocks.append({"kind": "h1", "text": text, "toc": toc})

    def h2(text: str, toc: bool = True) -> None:
        blocks.append({"kind": "h2", "text": text, "toc": toc})

    def h3(text: str, toc: bool = True) -> None:
        blocks.append({"kind": "h3", "text": text, "toc": toc})

    def p(text: str, indent: bool = True, align: str = "justify") -> None:
        blocks.append({"kind": "p", "text": text, "indent": indent, "align": align})

    def bullets(items: list[str]) -> None:
        blocks.append({"kind": "bullets", "items": items})

    def code_block(lines: list[str]) -> None:
        blocks.append({"kind": "code", "lines": lines})

    def table(number: str, title: str, headers: list[str], rows: list[list[str]], widths: list[float]) -> None:
        blocks.append(
            {
                "kind": "table",
                "number": number,
                "title": title,
                "caption": f"{number}: {title}",
                "headers": headers,
                "rows": rows,
                "widths": widths,
            }
        )

    def figure(number: str, title: str, key: str, source: str, width_cm: float = 15.2, framed: bool = False) -> None:
        blocks.append(
            {
                "kind": "figure",
                "number": number,
                "title": title,
                "caption": f"{number}: {title}",
                "path": str(figs[key]),
                "source": source,
                "width_cm": width_cm,
                "framed": framed,
            }
        )

    # ------------------------------------------------------------------
    # MỞ ĐẦU
    # ------------------------------------------------------------------
    h1("MỞ ĐẦU", new_page=True)
    h2("1. Tính cấp thiết của đề tài")
    p(
        "Trong bối cảnh đô thị hóa nhanh và sự phát triển mạnh mẽ của hạ tầng giao thông thông minh, "
        "các hệ thống vận tải công cộng và taxi đô thị sản sinh hàng chục triệu bản ghi chuyến đi mỗi năm. "
        "Tại thành phố New York (Hoa Kỳ), Ủy ban Taxi và Xe Limousine (NYC Taxi and Limousine Commission – TLC) "
        "công bố định kỳ dữ liệu chuyến đi của taxi vàng (Yellow Taxi) theo từng tháng dưới định dạng cột Apache Parquet. "
        "Riêng trong năm 2024, tổng quy mô tập dữ liệu đạt hơn **41,16 triệu bản ghi** (693,00 MB nén Parquet), phản ánh "
        "nhịp điệu di chuyển của một trong những đô thị sầm uất nhất thế giới theo từng giờ, từng ngày và từng khu vực."
    )
    p(
        "Tuy nhiên, việc khai thác trực tiếp khối dữ liệu nhiều chục triệu dòng bằng các công cụ bảng tính hoặc kịch bản "
        "đơn luồng truyền thống gặp nhiều trở ngại về bộ nhớ, thời gian xử lý và đặc biệt là khả năng kiểm soát chất lượng "
        "dữ liệu. Bản thân cơ quan phát hành TLC lưu ý rằng dữ liệu được gửi lên từ các nhà cung cấp thiết bị công nghệ "
        "(TPEP) và không đảm bảo độ chính xác tuyệt đối [1]. Thực tế khảo sát dữ liệu năm 2024 cho thấy sự tồn tại đồng thời "
        "của nhiều dạng sai lệch: thời lượng chuyến không dương, mốc thời gian lệch tháng, bản ghi trùng lặp tuyệt đối, "
        "hàng trăm nghìn chuyến có quãng đường bằng 0 hoặc giá cước âm, cùng gần 10% giá trị khuyết (NULL) ở các trường tùy chọn."
    )
    p(
        "Xuất phát từ nhu cầu thực tiễn và yêu cầu kỹ thuật của học phần Big Data trong chương trình Samsung Innovation Campus (SIC), "
        "đề tài **“Phân tích nhu cầu và chất lượng dữ liệu NYC Yellow Taxi năm 2024 bằng Apache Spark”** được triển khai "
        "nhằm xây dựng một đường ống xử lý theo lô (batch pipeline) khép kín, có khả năng tái chạy an toàn, minh bạch về "
        "quy tắc làm sạch, kiểm chứng bằng thực nghiệm đo lường và phục vụ trực quan hóa tương tác qua bảng điều khiển web."
    )

    h2("2. Mục tiêu nghiên cứu")
    h3("2.1. Mục tiêu tổng quát")
    p(
        "Thiết kế, triển khai và kiểm chứng một hệ thống xử lý và phân tích dữ liệu lớn theo kiến trúc phân tầng "
        "(Raw – Silver – Gold – Serving) sử dụng Apache Spark/PySpark, Apache Parquet, DuckDB và Streamlit trong môi trường "
        "Docker Compose, nhằm phân tích quy luật nhu cầu đi lại theo thời gian/khu vực, đánh giá toàn diện chất lượng bản ghi "
        "và đo lường hành vi hiệu năng cục bộ trên tập dữ liệu NYC Yellow Taxi năm 2024."
    )
    h3("2.2. Mục tiêu kỹ thuật cụ thể")
    bullets(
        [
            "Thu thập và kiểm định tính toàn vẹn của 12 tệp dữ liệu chuyến đi năm 2024 cùng bảng tra cứu 265 khu vực taxi thông qua mã băm SHA-256 và đối chiếu lược đồ vật lý bằng Apache Spark.",
            "Xây dựng tầng xử lý **Silver** tách biệt rõ ràng giữa dữ liệu hợp lệ (**accepted**) và dữ liệu cách ly (**quarantine/rejected**) kèm mã lý do cụ thể; bảo toàn giá trị NULL ở các trường tùy chọn (không nội suy) và gắn cờ bất thường (**anomaly flags**) không làm mất dấu dữ liệu.",
            "Xây dựng tầng phân tích **Gold** gồm 4 tập dữ liệu tổng hợp theo hợp đồng đơn vị hạt (grain) tường minh, hỗ trợ tái chạy ghi đè theo phân vùng tháng và cơ chế hoàn tác (rollback) khi gặp lỗi ghi.",
            "Thực hiện chuỗi thực nghiệm định lượng về khả năng mở rộng khối lượng cục bộ (1, 3, 6 và 12 tháng) và so sánh hiệu năng giữa hai định dạng lưu trữ **Parquet** và **CSV** trên cùng phép chiếu cột.",
            "Xây dựng bảng điều khiển trực quan hóa tiếng Việt bằng **Streamlit** kết hợp truy vấn **DuckDB** trực tiếp trên tầng Gold (chỉ đọc), đảm bảo không nạp dữ liệu mức chuyến đi thô vào lớp hiển thị.",
        ]
    )

    h2("3. Câu hỏi nghiên cứu")
    bullets(
        [
            "**RQ1:** Nhu cầu di chuyển bằng NYC Yellow Taxi năm 2024 biến động như thế nào theo tháng, ngày, khung giờ trong ngày và thứ trong tuần?",
            "**RQ2:** Những quận (borough) và khu vực đón/trả khách (pickup/drop-off zones) riêng lẻ nào có lưu lượng chuyến đi cao nhất? (Lưu ý: đồ án phân tích xếp hạng điểm đón và điểm trả độc lập, không xây dựng bảng cặp nguồn–đích OD-pair).",
            "**RQ3:** Tỷ lệ và bản chất của các bản ghi bị cách ly (quarantine), các trường hợp bất thường được gắn cờ (anomaly flags) và dữ liệu khuyết (NULL) trong tập dữ liệu năm 2024 ra sao?",
            "**RQ4:** Thời gian xử lý và kích thước dữ liệu đầu ra của cùng một bài toán tổng hợp thay đổi như thế nào khi mở rộng quy mô từ 1 tháng lên 3, 6 và 12 tháng trong môi trường Spark `local[4]`?",
            "**RQ5:** Trên cùng một phép chiếu 17 cột của dữ liệu tháng 01/2024, định dạng lưu trữ Parquet và CSV khác biệt ra sao về dung lượng, thời gian đọc và tổng thời gian thực thi?",
        ]
    )

    h2("4. Đối tượng và phạm vi nghiên cứu")
    bullets(
        [
            "**Đối tượng nghiên cứu:** Toàn bộ 12 tệp dữ liệu chuyến đi NYC TLC Yellow Taxi từ tháng 01/2024 đến tháng 12/2024 (41.169.720 bản ghi) kết hợp bảng tra cứu `taxi_zone_lookup.csv` (265 khu vực).",
            "**Phạm vi kỹ thuật:** Xử lý theo lô (batch processing) sử dụng Apache Spark/PySpark 4.3.0 ở chế độ cục bộ (`local[4]`), lưu trữ dạng cột Parquet, truy vấn OLAP nhúng bằng DuckDB và hiển thị bằng Streamlit bên trong Docker Compose trên một máy trạm Windows 11.",
            "**Giới hạn ngoài phạm vi:** Không xử lý dữ liệu Green Taxi/FHV, không xây dựng luồng thời gian thực (Kafka/Streaming), không triển khai cụm Hadoop HDFS/Hive đa máy chủ, không áp dụng mô hình học máy dự báo hay suy luận nhân quả.",
        ]
    )

    h2("5. Phương pháp nghiên cứu và bố cục báo cáo")
    p(
        "Đồ án kết hợp giữa nghiên cứu lý thuyết về hệ sinh thái Big Data và phương pháp kỹ thuật thực nghiệm có kiểm chứng: "
        "khảo sát dữ liệu thực tế trước khi chốt quy tắc làm sạch; phát triển theo từng giai đoạn từ thử nghiệm thí điểm 1 tháng "
        "(tháng 01/2024) rồi mới mở rộng đủ 12 tháng; kiểm thử đơn vị và kiểm thử đọc lại độc lập sau mỗi tầng dữ liệu; đo lường "
        "hiệu năng với 3 lần lặp và ghi nhận đầy đủ nhật ký, chỉ số JSON và ảnh chụp giao diện thực tế."
    )
    p("Ngoài phần Mở đầu, Tài liệu tham khảo và Phụ lục, nội dung chính của báo cáo gồm 5 chương:")
    bullets(
        [
            "**Chương 1 – Tổng quan về đề tài và cơ sở lý thuyết:** Trình bày đặc trưng Big Data của dữ liệu giao thông đô thị và nền tảng công nghệ sử dụng (Spark, Medallion, Parquet, DuckDB, Streamlit, Docker).",
            "**Chương 2 – Phân tích dữ liệu và thiết kế hệ thống:** Mô tả chi tiết lược đồ 19 trường dữ liệu gốc, sơ đồ kiến trúc tổng thể, hợp đồng làm sạch tầng Silver và thiết kế 4 bảng phân tích tầng Gold.",
            "**Chương 3 – Triển khai hệ thống:** Trình bày chi tiết cấu hình hạ tầng Docker Compose và hiện thực hóa từng giai đoạn từ thu thập, ETL Silver/Gold đến xây dựng Dashboard.",
            "**Chương 4 – Kết quả thực nghiệm, phân tích dữ liệu và đánh giá:** Công bố kết quả kiểm thử, phân tích chất lượng dữ liệu, kết quả khai phá nhu cầu năm 2024, benchmark hiệu năng, giao diện Dashboard thực tế và các khó khăn đã khắc phục.",
            "**Chương 5 – Kết luận và hướng phát triển:** Tổng kết các đóng góp đạt được, phân tích trung thực các giới hạn hiện tại và đề xuất định hướng mở rộng trong tương lai.",
        ]
    )

    # ------------------------------------------------------------------
    # CHƯƠNG 1
    # ------------------------------------------------------------------
    h1("CHƯƠNG 1. TỔNG QUAN VỀ ĐỀ TÀI VÀ CƠ SỞ LÝ THUYẾT")
    h2("1.1. Tổng quan bài toán phân tích dữ liệu giao thông đô thị và đặc trưng Big Data")
    p(
        "Dữ liệu giao thông đô thị từ hệ thống đồng hồ tính cước taxi ghi nhận liên tục vị trí đón/trả khách, thời điểm "
        "bắt đầu/kết thúc chuyến, quãng đường, số hành khách khai báo và cơ cấu cước phí. Việc phân tích tập dữ liệu này "
        "mang lại giá trị thiết thực cho quy hoạch giao thông, điều phối phương tiện tại các điểm nóng như sân bay hay trung "
        "tâm thương mại, cũng như kiểm toán chất lượng ghi nhận của các nhà cung cấp thiết bị."
    )
    p(
        "Xét theo mô hình đặc trưng Dữ liệu lớn (Big Data 4V/5V), bài toán NYC Yellow Taxi năm 2024 thể hiện rõ các khía cạnh sau:"
    )
    bullets(
        [
            "**Volume (Khối lượng):** 41.169.720 bản ghi giao dịch trong một năm (gần 700 MB ở trạng thái nén Parquet, vượt 4 GB khi giải nén ở dạng văn bản CSV tương đương), vượt xa giới hạn xử lý của các công cụ bảng tính thông thường (~1,04 triệu dòng/trang) và dễ gây tràn bộ nhớ RAM trên các kịch bản Pandas nạp toàn bộ.",
            "**Velocity (Tốc độ sinh dữ liệu):** Trung bình hơn 112.400 chuyến đi hợp lệ mỗi ngày (xấp xỉ 4.685 chuyến mỗi giờ và có thể vượt 159.000 chuyến/ngày trong cao điểm tháng 12), đòi hỏi đường ống phân vùng theo tháng để dễ dàng xử lý tăng trưởng theo chu kỳ.",
            "**Veracity (Độ tin cậy):** Là thách thức trọng tâm của đề tài. Dữ liệu thực tế chứa bản ghi trùng lặp, thời lượng âm hoặc bằng 0, mốc đón lệch tháng nguồn, gần 4,09 triệu bản ghi khuyết giá trị ở 5 trường tùy chọn và hàng trăm nghìn bản ghi có giá cước âm hoặc quãng đường bằng 0.",
            "**Value (Giá trị):** Chuyển hóa hàng chục triệu dòng giao dịch thô thành các bảng tổng hợp có đơn vị hạt rõ ràng, giúp nhận diện giờ cao điểm, sự chênh lệch luồng đi–đến giữa các quận và theo dõi chất lượng dữ liệu theo từng tháng.",
        ]
    )

    h2("1.2. Cơ sở lý thuyết về nền tảng công nghệ sử dụng")
    h3("1.2.1. Apache Spark, PySpark và trình tối ưu hóa Catalyst")
    p(
        "Apache Spark là nền tảng tính toán phân tán mã nguồn mở hỗ trợ xử lý dữ liệu quy mô lớn thông qua tính toán trên "
        "bộ nhớ trong (in-memory computing), khắc phục nút thắt đọc/ghi đĩa liên tục giữa các giai đoạn của mô hình "
        "Hadoop MapReduce truyền thống [4], [5]. Trong Spark, toàn bộ chuỗi phép biến đổi (transformation) như lọc, chiếu cột, "
        "ghép bảng (join) hay gom nhóm được ghi nhận theo cơ chế đánh giá lười (lazy evaluation) thành một đồ thị có hướng "
        "không chu trình (**DAG**); việc thực thi chỉ diễn ra khi gọi các toán tử hành động (action) như ghi tệp hoặc đếm số dòng."
    )
    p(
        "Ở tầng giao diện bậc cao, **PySpark DataFrame API** kết hợp với **Catalyst Optimizer** tự động thực hiện các bước "
        "tối ưu hóa logic và vật lý gồm: đẩy điều kiện lọc xuống sớm nhất (predicate pushdown), cắt tỉa các cột không dùng "
        "(column pruning) ngay khi đọc Parquet và sinh mã bytecode tối ưu qua động cơ Tungsten. Đặc biệt, tính năng "
        "**Adaptive Query Execution (AQE)** giúp điều chỉnh động kế hoạch thực thi và số phân vùng shuffle dựa trên thống kê "
        "thời gian chạy. Bảng 1.1 tóm tắt sự khác biệt cơ bản giữa Hadoop MapReduce và Apache Spark."
    )
    table(
        "Bảng 1.1",
        "So sánh cơ chế xử lý giữa Hadoop MapReduce và Apache Spark",
        ["Tiêu chí kỹ thuật", "Hadoop MapReduce", "Apache Spark"],
        [
            ["Lưu trạng thái trung gian", "Ghi bắt buộc xuống đĩa cứng HDFS sau mỗi pha Map/Reduce", "Lưu trữ ưu tiên trên RAM phân tán hoặc tự động tràn đĩa an toàn"],
            ["Mô hình lập trình", "Giới hạn ở hai hàm cố định Map và Reduce", "Hơn 80 toán tử biến đổi, hỗ trợ DataFrame API và Spark SQL"],
            ["Tối ưu hóa truy vấn", "Không có trình tối ưu hóa cây truy vấn tích hợp", "Catalyst Optimizer, Tungsten và Adaptive Query Execution (AQE)"],
            ["Khả năng phục hồi lỗi", "Phụ thuộc nhân bản khối dữ liệu trên đĩa", "Tái tạo phân vùng tự động nhờ đồ thị dòng dõi (Lineage DAG)"],
            ["Phù hợp với đồ án", "Độ trễ I/O cao, cấu hình nặng trên máy đơn", "Chạy linh hoạt ở chế độ local[4], chuẩn mực cho ETL batch và phân tích"],
        ],
        [3.6, 5.8, 6.6],
    )
    p(
        "Cần nhấn mạnh rằng trong phạm vi đồ án này, Apache Spark được triển khai ở chế độ cục bộ (`local[4]`) bên trong "
        "một container Docker duy nhất để tận dụng mô hình lập trình DataFrame, quản lý bộ nhớ phân vùng và kiểm soát chất lượng "
        "dữ liệu trên hơn 41 triệu dòng. Cấu hình này không đồng nghĩa với một cụm phân tán nhiều nút (multi-node cluster)."
    )

    h3("1.2.2. Kiến trúc phân tầng Medallion (Raw – Silver – Gold)")
    p(
        "Để đảm bảo khả năng truy vết nguồn gốc dữ liệu (data lineage) và tái lập kết quả khi thay đổi quy tắc nghiệp vụ, "
        "hệ thống áp dụng tư duy phân tầng Medallion [6]:"
    )
    bullets(
        [
            "**Tầng Raw (tương đương Bronze):** Lưu trữ nguyên bản, bất biến các tệp Parquet nguồn từ NYC TLC và bảng tra cứu khu vực, đi kèm tệp manifest ghi nhận URL, thời gian tải và mã băm SHA-256.",
            "**Tầng Silver:** Dữ liệu sau khi chuẩn hóa tên cột, ép kiểu tường minh, làm giàu tên khu vực/quận và áp dụng bộ lọc chất lượng. Thay vì âm thầm xóa bản ghi lỗi, tầng Silver tách thành hai nhánh **accepted** (hợp lệ, có gắn mảng cờ bất thường `quality_flags`) và **rejected/quarantine** (cách ly, có gắn mảng mã lý do `quality_reasons`) để đảm bảo đối soát tuyệt đối: `Raw = Accepted + Rejected`.",
            "**Tầng Gold:** Các bảng dữ liệu tổng hợp theo đơn vị hạt (grain) nghiệp vụ rõ ràng (theo thời gian, theo khu vực đón/trả và tổng hợp chất lượng theo tháng), tối ưu cho truy vấn phân tích độ trễ thấp ở tầng hiển thị.",
        ]
    )

    h3("1.2.3. Định dạng lưu trữ hướng cột Apache Parquet")
    p(
        "Apache Parquet là định dạng lưu trữ mã nguồn mở tổ chức dữ liệu theo cột (columnar storage) thay vì theo dòng như CSV [7]. "
        "Mỗi tệp Parquet chia thành các nhóm dòng (row groups), bên trong lưu liên tiếp giá trị của từng cột cùng phần siêu dữ liệu "
        "(footer metadata) chứa lược đồ vật lý và thống kê min/max. Nhờ dữ liệu cùng cột có tính tương đồng cao, Parquet đạt tỷ lệ "
        "nén vượt trội (mặc định nén Snappy trong Spark) và cho phép trình truy vấn chỉ đọc đúng các cột cần thiết (column pruning), "
        "giảm đáng kể lưu lượng I/O đĩa so với CSV."
    )

    h3("1.2.4. DuckDB, Streamlit và Docker Compose")
    p(
        "**DuckDB** là hệ quản trị cơ sở dữ liệu phân tích OLAP nhúng (in-process) với động cơ thực thi vector hóa theo cột, "
        "cho phép chạy truy vấn SQL trực tiếp trên hệ thống tệp Parquet phân vùng Hive (`year=2024/month=MM`) mà không cần "
        "triển khai máy chủ cơ sở dữ liệu trung gian [8]. **Streamlit** là khung phát triển ứng dụng web phân tích dữ liệu bằng "
        "Python, hỗ trợ bộ đệm (`st.cache_data`) và tạo giao diện biểu đồ tương tác nhanh chóng [9]. Toàn bộ hệ thống được "
        "đóng gói bằng **Docker Compose** [10] thành hai container tách biệt nhằm cô lập thư viện phụ thuộc và giới hạn tài nguyên "
        "CPU/RAM rõ ràng. Bảng 1.2 tổng hợp danh mục công nghệ thực sự được cài đặt và vận hành trong đồ án."
    )
    table(
        "Bảng 1.2",
        "Tổng hợp công nghệ sử dụng và vai trò thực tế trong hệ thống",
        ["Công nghệ / Phiên bản", "Tầng kiến trúc", "Vai trò thực tế trong hệ thống"],
        [
            ["Docker Compose v5.7.1", "Hạ tầng & Điều phối", "Đóng gói, cô lập phụ thuộc và áp trần tài nguyên 2 container `spark` và `dashboard`"],
            ["Apache Spark / PySpark 4.3.0", "Xử lý & Phân tích", "Kiểm định schema nguồn, ETL tầng Silver, tổng hợp/xác thực Gold và chạy benchmark"],
            ["Python 3.10.12 & OpenJDK 21", "Môi trường thực thi", "Ngôn ngữ cài đặt mã nguồn ETL, kiểm thử `unittest` và máy ảo JVM cho Spark"],
            ["Apache Parquet (Snappy)", "Lưu trữ dữ liệu", "Định dạng đầu vào chuẩn từ TLC và định dạng lưu trữ phân vùng cho Silver/Gold"],
            ["DuckDB (nhúng)", "Tầng truy vấn OLAP", "Truy vấn SQL trực tiếp trên 4 tập dữ liệu Gold Parquet ở chế độ chỉ đọc"],
            ["Streamlit", "Tầng trực quan hóa", "Giao diện web tiếng Việt gồm 3 tab lọc tương tác (chỉ hiển thị aggregate)"],
        ],
        [4.2, 3.6, 8.2],
    )

    h2("1.3. Kết luận chương 1")
    p(
        "Chương 1 đã làm rõ bối cảnh bài toán phân tích dữ liệu giao thông đô thị gắn với các đặc trưng Big Data của tập "
        "NYC Yellow Taxi 2024, đồng thời trình bày cơ sở lý thuyết về các công nghệ cốt lõi thực sự được sử dụng trong đồ án. "
        "Kiến trúc phân tầng Raw–Silver–Gold kết hợp Spark, Parquet, DuckDB và Streamlit tạo nên nền tảng khoa học và gọn nhẹ, "
        "làm tiền đề trực tiếp cho bước phân tích dữ liệu và thiết kế chi tiết ở Chương 2."
    )

    # ------------------------------------------------------------------
    # CHƯƠNG 2
    # ------------------------------------------------------------------
    h1("CHƯƠNG 2. PHÂN TÍCH DỮ LIỆU VÀ THIẾT KẾ HỆ THỐNG")
    h2("2.1. Mô tả tập dữ liệu NYC TLC Yellow Taxi 2024 và bảng tra cứu khu vực")
    p(
        "Nguồn dữ liệu chính của đề tài được tải trực tiếp từ cổng dữ liệu công khai của NYC Taxi and Limousine Commission (TLC) [1], "
        "bao gồm 12 tệp Parquet tương ứng 12 tháng của năm 2024 (`yellow_tripdata_2024-01.parquet` đến `2024-12.parquet`) và "
        "1 tệp bảng tra cứu khu vực taxi (`taxi_zone_lookup.csv`). Quá trình tải dữ liệu ngày 23/11/2026 ghi nhận thành công "
        "13/13 tệp với mã HTTP 200, lưu đầy đủ đường dẫn gốc, kích thước byte và mã băm SHA-256 trong `data/metadata/acquisition_manifest.json`."
    )
    p(
        "Về mặt pháp lý và tính đại diện: trang phát hành TLC dẫn chiếu đến Điều khoản sử dụng của NYC.gov [3] và chưa xác nhận "
        "một giấy phép phân phối lại riêng biệt cho các tệp tải trực tiếp; do đó dữ liệu thô chỉ lưu cục bộ ngoài Git và không phân "
        "phối lại. Bên cạnh đó, tập dữ liệu chỉ phản ánh các chuyến Yellow Taxi do nhà cung cấp gửi lên, không đại diện toàn bộ "
        "phương tiện di chuyển tại New York và trường `tip_amount` không bao gồm tiền tip bằng tiền mặt [2]. Bảng 2.1 tóm tắt "
        "phạm vi dữ liệu sau khi kiểm định bằng Spark."
    )
    table(
        "Bảng 2.1",
        "Phạm vi và đặc tính tập dữ liệu nguồn NYC TLC Yellow Taxi 2024",
        ["Thuộc tính", "Giá trị quan sát thực tế"],
        [
            ["Nguồn phát hành", "NYC Taxi and Limousine Commission (TLC) – Yellow Taxi Trip Records"],
            ["Phạm vi thời gian", "12 tháng năm 2024 (từ 01/01/2024 đến 31/12/2024; 366 ngày – năm nhuận)"],
            ["Tổng số bản ghi chuyến đi", f"{fmt_int(SILVER['source_rows'])} dòng (kiểm định bằng Spark trên đủ 12 tệp)"],
            ["Dung lượng 12 tệp Raw Parquet", "693.001.713 bytes (~693,00 MB thập phân / ~660,90 MiB)"],
            ["Lược đồ vật lý nguồn", "19 cột đồng nhất trên cả 12 tệp (không chứa `cbd_congestion_fee` của năm 2025)"],
            ["Bảng tra cứu Taxi Zone", "265 khu vực duy nhất, 4 cột (`taxi_zone_lookup.csv`, 12.331 bytes)"],
            ["Giới hạn pháp lý & đại diện", "Lưu cục bộ ngoài Git; không đại diện mọi loại hình vận tải NYC; không gồm tip tiền mặt"],
        ],
        [4.8, 11.2],
    )
    p(
        "Từ điển dữ liệu chính thức của TLC [2] giải thích ngữ nghĩa nghiệp vụ của từng trường, trong khi kiểu dữ liệu vật lý "
        "được xác minh trực tiếp qua `observed_source_profile.json` do Spark đọc từ siêu dữ liệu Parquet. Toàn bộ 19 cột nguồn "
        "cùng quy tắc xử lý sang tầng Silver được trình bày chi tiết tại Bảng 2.2, và bảng tra cứu 4 cột tại Bảng 2.3."
    )
    table(
        "Bảng 2.2",
        "Cấu trúc chi tiết 19 trường dữ liệu vật lý của tập chuyến đi Yellow Taxi 2024",
        ["Tên trường nguồn", "Kiểu vật lý Spark", "Mô tả nghiệp vụ", "Quy tắc chuẩn hóa tầng Silver"],
        [
            ["VendorID", "int", "Mã nhà cung cấp thiết bị TPEP", "Đổi thành `vendor_id` (`int`), giữ nguyên mã"],
            ["tpep_pickup_datetime", "timestamp_ntz", "Thời điểm bật đồng hồ đón khách", "Bắt buộc; phải thuộc đúng tháng nguồn; dẫn xuất ngày/giờ/thứ"],
            ["tpep_dropoff_datetime", "timestamp_ntz", "Thời điểm tắt đồng hồ trả khách", "Bắt buộc; phải lớn hơn pickup để tính `trip_duration_minutes`"],
            ["passenger_count", "bigint", "Số hành khách do tài xế nhập", "Ép `int`; tùy chọn, bảo toàn giá trị NULL (không impute)"],
            ["trip_distance", "double", "Quãng đường chuyến đi (dặm)", "Bắt buộc; loại nếu NULL/âm; gắn cờ nếu = 0 hoặc > 100 dặm"],
            ["RatecodeID", "bigint", "Mã biểu giá áp dụng cuối chuyến", "Ép `int`; tùy chọn, bảo toàn giá trị NULL"],
            ["store_and_fwd_flag", "string", "Cờ lưu tạm trên xe trước khi truyền", "Cắt khoảng trắng, viết hoa; bảo toàn NULL"],
            ["PULocationID", "int", "Mã khu vực đón khách TLC", "Bắt buộc; ghép bảng lookup; quarantine nếu không tồn tại"],
            ["DOLocationID", "int", "Mã khu vực trả khách TLC", "Bắt buộc; ghép bảng lookup; quarantine nếu không tồn tại"],
            ["payment_type", "bigint", "Mã phương thức thanh toán", "Ép `int`; bảo toàn giá trị nguồn"],
            ["fare_amount", "double", "Cước đồng hồ theo thời gian & quãng đường", "Giữ nguyên giá trị; gắn cờ `NEGATIVE_FARE_AMOUNT` nếu < 0"],
            ["extra", "double", "Phụ phí ngoài giờ/cao điểm", "Giữ nguyên kiểu `double`"],
            ["mta_tax", "double", "Thuế MTA kích hoạt theo cước", "Giữ nguyên kiểu `double`"],
            ["tip_amount", "double", "Tiền tip thanh toán thẻ (không gồm tiền mặt)", "Giữ nguyên kiểu `double`; ghi chú giới hạn độ phủ"],
            ["tolls_amount", "double", "Tổng phí cầu đường trong chuyến", "Giữ nguyên kiểu `double`"],
            ["improvement_surcharge", "double", "Phụ phí cải thiện dịch vụ", "Giữ nguyên kiểu `double`"],
            ["total_amount", "double", "Tổng tiền tính khách (không gồm tip mặt)", "Giữ nguyên giá trị; gắn cờ `NEGATIVE_TOTAL_AMOUNT` nếu < 0"],
            ["congestion_surcharge", "double", "Phụ phí tắc nghẽn bang New York", "Tùy chọn; bảo toàn NULL"],
            ["Airport_fee", "double", "Phí đón khách tại sân bay JFK/LGA", "Đổi tên `airport_fee`; tùy chọn, bảo toàn NULL"],
        ],
        [3.9, 2.3, 4.9, 4.9],
    )
    table(
        "Bảng 2.3",
        "Cấu trúc bảng tra cứu khu vực taxi (taxi_zone_lookup.csv, 265 bản ghi)",
        ["Tên cột", "Kiểu dữ liệu", "Ý nghĩa nghiệp vụ", "Vai trò làm giàu dữ liệu"],
        [
            ["LocationID", "int", "Khóa chính định danh duy nhất 265 vùng (1–265)", "Khóa ghép (join key) với `PULocationID` và `DOLocationID`"],
            ["Borough", "string", "Tên quận/khu vực (Manhattan, Queens, Brooklyn...)", "Tạo cột `pickup_borough` và `dropoff_borough`"],
            ["Zone", "string", "Tên chi tiết khu vực (vd: JFK Airport, Midtown Center)", "Tạo cột `pickup_zone_name` và `dropoff_zone_name`"],
            ["service_zone", "string", "Phân loại vùng phục vụ của TLC (Yellow Zone, Airports...)", "Thông tin tham chiếu bổ sung về phạm vi hoạt động"],
        ],
        [2.8, 2.2, 5.6, 5.4],
    )

    h2("2.2. Thiết kế kiến trúc hệ thống tổng thể và luồng dữ liệu")
    p(
        "Hệ thống được thiết kế theo mô hình xử lý theo lô 4 tầng tách biệt rõ ràng giữa lưu trữ nguyên bản, xử lý làm sạch, "
        "tổng hợp phân tích và phục vụ trực quan hóa (Hình 2.1). Hai dịch vụ Docker Compose vận hành độc lập: container `spark` "
        "được cấp tối đa 4 CPU và 8 GiB RAM để chạy PySpark `local[4]` cho các tác vụ nặng; container `dashboard` chỉ sử dụng "
        "1 CPU và 2 GiB RAM, gắn thư mục `data/gold/` ở chế độ **chỉ đọc (read-only)** và chỉ mở cổng `127.0.0.1:8501` cục bộ. "
        "Cách tách biệt này ngăn lớp giao diện truy cập trái phép vào dữ liệu thô hoặc gây ảnh hưởng tài nguyên tới cụm xử lý Spark."
    )
    figure(
        "Hình 2.1",
        "Sơ đồ kiến trúc tổng thể và luồng xử lý dữ liệu 4 tầng của hệ thống",
        "fig_2_1",
        "Nguồn: Tự tổng hợp từ cấu hình triển khai `docker-compose.yml` và các module `src/nyc_taxi/`, `dashboard/`.",
        width_cm=15.6,
    )

    h2("2.3. Thiết kế quy tắc làm sạch và kiểm soát chất lượng tầng Silver")
    p(
        "Khác với cách tiếp cận loại bỏ im lặng thường gây mất khả năng kiểm toán, tầng Silver áp dụng hợp đồng chất lượng "
        "hai lớp dựa trên kết quả khảo sát thực tế tháng 01/2024 trước khi mở rộng toàn năm:"
    )
    bullets(
        [
            "**Nhóm quy tắc cách ly (Quarantine – `rejected`):** Áp dụng cho các vi phạm tính hợp lệ cấu trúc hoặc thời gian–không gian không thể sửa chữa một cách an toàn. Mọi bản ghi bị từ chối đều được lưu đầy đủ kèm mảng `quality_reasons` (31 cột).",
            "**Nhóm cờ bất thường (Anomaly Flags – giữ trong `accepted`):** Áp dụng cho các trường hợp ngoại lai nhưng vẫn có thể tồn tại trong thực tế vận hành (như chuyến hủy ngay có quãng đường bằng 0 hoặc điều chỉnh hoàn tiền tạo cước âm). Các bản ghi này được giữ lại trong tập `accepted` (30 cột) cùng mảng `quality_flags` để phục vụ thống kê minh bạch mà không làm sai lệch tổng lượng chuyến.",
            "**Chính sách bảo toàn NULL:** Năm trường tùy chọn (`passenger_count`, `ratecode_id`, `store_and_fwd_flag`, `congestion_surcharge`, `airport_fee`) được giữ nguyên giá trị `NULL`, tuyệt đối không điền khuyết bằng 0 hoặc trung vị nhằm tránh gây sai lệch phân bố thống kê.",
            "**Khử trùng lặp có truy vết:** Khi xuất hiện nhiều bản sao giống hệt nhau trên toàn bộ 19 cột gốc, hệ thống giữ lại đúng 1 bản ghi trong `accepted` và chuyển các bản sao dư thừa sang `rejected` với mã `DUPLICATE_EXACT`.",
        ]
    )
    table(
        "Bảng 2.4",
        "Quy tắc kiểm soát chất lượng, quarantine và gắn cờ bất thường tầng Silver",
        ["Nhóm xử lý", "Điều kiện phát hiện", "Mã chất lượng (Code)", "Hướng xử lý & Mục đích"],
        [
            ["Quarantine", "Thiếu pickup/dropoff timestamp, location ID hoặc distance", "`MISSING_*`", "Đưa sang `rejected`; không đủ thông tin tối thiểu của chuyến đi"],
            ["Quarantine", "Thời điểm `pickup_datetime` nằm ngoài tháng của tệp nguồn", "`PICKUP_OUTSIDE_SOURCE_MONTH`", "Đưa sang `rejected`; bảo đảm nhất quán phân vùng `year/month`"],
            ["Quarantine", "`dropoff_datetime <= pickup_datetime` (thời lượng ≤ 0)", "`NONPOSITIVE_TRIP_DURATION`", "Đưa sang `rejected`; khoảng thời gian chuyến phải dương"],
            ["Quarantine", "`trip_distance < 0`", "`NEGATIVE_TRIP_DISTANCE`", "Đưa sang `rejected`; quãng đường vật lý không thể âm"],
            ["Quarantine", "Mã `PULocationID` hoặc `DOLocationID` không có trong 265 vùng", "`UNKNOWN_*_ZONE_ID`", "Đưa sang `rejected`; tránh bản ghi không ánh xạ được khu vực"],
            ["Quarantine", "Bản sao trùng khớp hoàn toàn 19 cột nguồn (từ bản thứ 2)", "`DUPLICATE_EXACT`", "Giữ 1 bản trong `accepted`, đưa bản dư sang `rejected`"],
            ["Anomaly Flag", "`trip_distance == 0`", "`ZERO_TRIP_DISTANCE`", "Giữ trong `accepted` + gắn cờ theo dõi trường hợp biên"],
            ["Anomaly Flag", "`trip_distance > 100` dặm", "`TRIP_DISTANCE_OVER_100_MILES`", "Giữ trong `accepted` + gắn cờ theo dõi ngoại lai quãng đường"],
            ["Anomaly Flag", "`trip_duration_minutes > 1440` (trên 24 giờ)", "`TRIP_DURATION_OVER_24_HOURS`", "Giữ trong `accepted` + gắn cờ theo dõi lỗi đồng hồ/treo ca"],
            ["Anomaly Flag", "`fare_amount < 0` hoặc `total_amount < 0`", "`NEGATIVE_FARE_AMOUNT` / `NEGATIVE_TOTAL_AMOUNT`", "Giữ trong `accepted` + gắn cờ (có thể là giao dịch hoàn/điều chỉnh)"],
        ],
        [2.2, 4.8, 4.8, 4.2],
    )
    p(
        "Ngoài 19 cột chuẩn hóa, tầng Silver bổ sung các cột dẫn xuất phục vụ phân tích gồm: `trip_duration_minutes` (hiệu "
        "thời gian tính bằng phút trên kiểu `timestamp_ntz` không gán múi giờ), `pickup_date`, `pickup_hour` (0–23), "
        "`pickup_weekday` (theo quy ước Spark: Chủ nhật = 1 đến Thứ bảy = 7), `source_year`, `source_month` và 4 cột tên "
        "khu vực/quận đón–trả được ghép từ bảng lookup."
    )

    h2("2.4. Thiết kế tầng phân tích Gold và ngữ nghĩa đo lường")
    p(
        "Tầng Gold chỉ đọc dữ liệu từ tầng Silver (tuyệt đối không đọc lại dữ liệu thô) và xuất ra 4 tập dữ liệu Parquet "
        "phân vùng kiểu Hive theo `year=2024/month=MM/`. Thiết kế đơn vị hạt (grain) của từng bảng được trình bày ở Bảng 2.5 "
        "và danh mục 9 chỉ số đo lường dùng chung cho 3 bảng nhu cầu tại Bảng 2.6."
    )
    table(
        "Bảng 2.5",
        "Thiết kế bốn tập dữ liệu phân tích tầng Gold và đơn vị hạt (grain)",
        ["Tên tập dữ liệu Gold", "Đơn vị hạt (Grain – 1 dòng cho mỗi tổ hợp)", "Khóa nhóm (Key Schema)", "Mục đích phân tích"],
        [
            ["`demand_by_time`", "Tháng nguồn + ngày/giờ/thứ đón khách", "`source_year`, `source_month`, `pickup_date`, `pickup_hour`, `pickup_weekday`", "Nguồn duy nhất tính KPI tổng chuyến và chuỗi thời gian (RQ1)"],
            ["`demand_by_pickup_zone`", "Hạt thời gian + khu vực đón khách", "Khóa thời gian + `pickup_location_id`, `pickup_zone_name`, `pickup_borough`", "Xếp hạng nhu cầu đón khách theo quận và zone (RQ1, RQ2)"],
            ["`demand_by_dropoff_zone`", "Hạt thời gian đón + khu vực trả khách", "Khóa thời gian + `dropoff_location_id`, `dropoff_zone_name`, `dropoff_borough`", "Xếp hạng điểm đến của các chuyến khởi hành trong khung giờ đón (RQ2)"],
            ["`quality_summary`", "Tháng nguồn + danh mục + mã chất lượng", "`source_year`, `source_month`, `quality_category`, `quality_code`", "Theo dõi accepted/rejected, reasons, flags và tỷ lệ NULL (RQ3)"],
        ],
        [4.1, 3.8, 4.3, 3.8],
    )
    table(
        "Bảng 2.6",
        "Danh mục các chỉ số đo lường (measures) trong ba bảng nhu cầu tầng Gold",
        ["Tên cột chỉ số", "Kiểu dữ liệu", "Công thức tính & Đơn vị", "Ghi chú ngữ nghĩa"],
        [
            ["`trip_count`", "bigint", "Đếm số dòng Silver accepted trong nhóm", "Tổng `trip_count` mỗi bảng nhu cầu đều bằng 41.155.786"],
            ["`total_trip_distance_miles`", "double", "Tổng `trip_distance` khác NULL (dặm)", "Bao gồm cả chuyến gắn cờ ngoại lai để đồng nhất với nguồn"],
            ["`avg_trip_distance_miles`", "double", "Trung bình `trip_distance` khác NULL (dặm)", "Spark `avg` tự động bỏ qua NULL, không nội suy"],
            ["`total_trip_duration_minutes`", "double", "Tổng `trip_duration_minutes` (phút)", "Tính trên dữ liệu đã qua kiểm định thời lượng > 0"],
            ["`avg_trip_duration_minutes`", "double", "Trung bình `trip_duration_minutes` (phút)", "Phản ánh thời gian di chuyển trung bình theo khung giờ/vùng"],
            ["`reported_passenger_count`", "bigint", "Tổng `passenger_count` khác NULL", "Chỉ tính các chuyến có khai báo hành khách; không ước lượng"],
            ["`total_fare_amount`", "double", "Tổng `fare_amount` khác NULL (USD)", "Gồm cả giá trị âm đã gắn cờ; mang tính mô tả nguồn"],
            ["`total_tip_amount`", "double", "Tổng `tip_amount` khác NULL (USD)", "Không bao gồm tiền tip trả bằng tiền mặt"],
            ["`total_amount`", "double", "Tổng `total_amount` khác NULL (USD)", "Không phải doanh thu tài chính đã kiểm toán"],
        ],
        [4.5, 1.8, 4.7, 5.0],
    )
    p(
        "Hai nguyên tắc ngữ nghĩa quan trọng được chuẩn hóa trong thiết kế Gold: thứ nhất, bảng `demand_by_dropoff_zone` "
        "được gom nhóm theo **thời điểm đón khách (pickup bucket)** chứ không phải thời điểm trả khách, giúp trả lời nhất quán "
        "câu hỏi điểm đến của các chuyến khởi hành trong một khoảng thời gian; thứ hai, trong bảng `quality_summary`, các mã "
        "lý do quarantine và cờ bất thường có thể **chồng lấp** trên cùng một chuyến (ví dụ một chuyến vừa có `fare_amount < 0` "
        "vừa có `total_amount < 0`), do đó không được phép cộng dồn số lượng các mã để suy ra tổng số bản ghi duy nhất."
    )

    h2("2.5. Thiết kế tầng trực quan hóa Dashboard")
    p(
        "Tầng trực quan hóa được thiết kế xoay quanh nguyên tắc an toàn dữ liệu và phản hồi nhanh: ứng dụng Streamlit chỉ đọc "
        "4 bảng tổng hợp Gold qua truy vấn SQL của DuckDB, xác thực đầy đủ lược đồ vật lý trước khi thực thi truy vấn và không "
        "bao giờ nạp dữ liệu mức chuyến đi thô vào bộ nhớ. Giao diện gồm thanh bộ lọc bên trái (chọn tháng nguồn 01–12/2024 và "
        "khoảng ngày pickup) cùng 3 tab chức năng chính: (1) *Tổng quan nhu cầu* (KPI từ `demand_by_time`, chuỗi ngày, phân bố giờ "
        "và thứ); (2) *Phân tích khu vực* (chuyển đổi Điểm đón/Điểm trả, lọc quận, Top 20 khu vực); và (3) *Chất lượng dữ liệu* "
        "(chỉ áp dụng bộ lọc tháng theo grain của `quality_summary`, kèm cảnh báo tường minh về tính chồng lấp của mã lỗi/cờ và bảo toàn NULL)."
    )

    h2("2.6. Kết luận chương 2")
    p(
        "Chương 2 đã phân tích chi tiết cấu trúc 19 trường vật lý của nguồn NYC TLC 2024, thiết lập kiến trúc 4 tầng cô lập "
        "tài nguyên bằng Docker Compose và xác định rõ hợp đồng làm sạch Silver cùng thiết kế 4 bảng Gold. Các đặc tả này "
        "đảm bảo tính minh bạch và nhất quán xuyên suốt quá trình cài đặt thực tế ở Chương 3."
    )

    # ------------------------------------------------------------------
    # CHƯƠNG 3
    # ------------------------------------------------------------------
    h1("CHƯƠNG 3. TRIỂN KHAI HỆ THỐNG")
    h2("3.1. Cấu hình môi trường và hạ tầng Docker Compose")
    p(
        "Hệ thống được triển khai và kiểm thử trực tiếp trên máy trạm cá nhân chạy Windows 11 với Docker Desktop sử dụng "
        "backend Linux/WSL2. Nhằm đảm bảo tính tái lập cao mà không phụ thuộc vào cài đặt Python/Java trên máy chủ host, "
        "tệp `docker-compose.yml` định nghĩa hai service tách biệt hoàn toàn: `spark` (dựa trên image chính thức "
        "`apache/spark:4.3.0-java21-python3`) và `dashboard` (đóng gói từ `dashboard/Dockerfile` cùng danh sách thư viện "
        "cố định phiên bản tại `requirements-dashboard.txt`). Bảng 3.1 ghi nhận cấu hình phần cứng và phần mềm thực tế."
    )
    table(
        "Bảng 3.1",
        "Cấu hình môi trường phần cứng và phần mềm triển khai thực tế",
        ["Thành phần", "Thông số quan sát thực tế"],
        [
            ["Hệ điều hành máy chủ", "Windows 11 Home Single Language 64-bit (build 26300), WSL 3.0.5"],
            ["Bộ vi xử lý & RAM máy chủ", "Intel Core i5-12450H (8 nhân / 12 luồng logic); RAM khả dụng 15,7 GB"],
            ["Nền tảng container", "Docker Desktop 4.100.0 · Docker CLI 29.9.3 · Docker Compose v5.7.1"],
            ["Service `spark`", "Image `apache/spark:4.3.0-java21-python3`; giới hạn **4 CPU / 8 GiB RAM**"],
            ["Môi trường trong `spark`", "Spark/PySpark 4.3.0 · OpenJDK 21.0.13 · Python 3.10.12"],
            ["Cấu hình Spark cục bộ", "`local[4]`, `driver.memory=4g`, `shuffle.partitions=8`, AQE=true, `mergeSchema=false`"],
            ["Service `dashboard`", "Image `nyc-taxi-dashboard:local` (DuckDB + Streamlit + Pandas); **1 CPU / 2 GiB RAM**"],
            ["Chính sách bảo mật Dashboard", "Gắn `data/gold/` chế độ chỉ đọc (`:ro`), chỉ lắng nghe `127.0.0.1:8501`"],
        ],
        [5.0, 11.0],
    )

    h2("3.2. Giai đoạn 1: Thu thập và kiểm định dữ liệu nguồn")
    p(
        "Kịch bản `scripts/acquire_data.py` tự động tải các tệp còn thiếu từ máy chủ TLC, hỗ trợ tiếp tục tải dở (HTTP Range "
        "với tệp tạm `.part`), tính toán mã băm SHA-256 và ghi nhật ký xuất xứ vào `data/metadata/acquisition_manifest.json`. "
        "Sau khi tải xong, mô-đun `src/nyc_taxi/profile_sources.py` sử dụng Spark đọc tuần tự toàn bộ 12 tệp Parquet và tệp "
        "`taxi_zone_lookup.csv`, đối chiếu lại kích thước byte, mã băm SHA-256, đếm chính xác tổng 41.169.720 bản ghi và xác nhận "
        "cả 12 tệp đều mang chung một lược đồ 19 cột mà không phát sinh sai lệch kiểu dữ liệu (schema drift)."
    )

    h2("3.3. Giai đoạn 2: Xây dựng đường ống xử lý tầng Silver")
    p(
        "Đường ống tầng Silver được cài đặt trong `src/nyc_taxi/silver_etl.py` và điều phối qua `scripts/run_silver_etl.py` "
        "(hỗ trợ chạy thí điểm `--month 1` hoặc toàn năm `--all`). Luồng xử lý cho từng tháng thực hiện 5 bước chính:"
    )
    bullets(
        [
            "**Kiểm tra hợp đồng đầu vào:** Xác minh đủ 19 cột bắt buộc trước khi biến đổi, tránh lỗi âm thầm nếu nguồn thay đổi cấu trúc.",
            "**Khử trùng lặp có kiểm soát:** Sử dụng hàm cửa sổ `row_number()` phân vùng theo toàn bộ 19 cột nguồn để đánh dấu các bản sao từ vị trí thứ 2 trở đi bằng mã `DUPLICATE_EXACT` thay vì xóa bỏ bằng `dropDuplicates()`.",
            "**Chuẩn hóa và làm giàu:** Ép kiểu tường minh, tính thời lượng chuyến `trip_duration_minutes`, trích xuất `pickup_date`/`pickup_hour`/`pickup_weekday`, và thực hiện `broadcast join` với bảng 265 khu vực để gắn tên zone/borough mà không phát sinh shuffle lớn.",
            "**Phân tách Accepted / Quarantine và gắn cờ:** Xây dựng mảng `quality_reasons` để định tuyến sang `rejected`, đồng thời gắn mảng `quality_flags` cho các bản ghi `accepted` mà vẫn bảo toàn giá trị NULL ở 5 trường tùy chọn.",
            "**Xuất bản an toàn theo phân vùng tháng (Staging/Overwrite):** Dữ liệu mỗi tháng được ghi vào thư mục tạm (`staging`) rồi mới hoán đổi vào đường dẫn đích `data/silver/year=2024/month=MM/{accepted,rejected}/`, kèm ghi tệp chỉ số JSON tại `results/metrics/silver_etl_2024-MM.json` nhằm bảo đảm chạy lại nhiều lần không gây nhân đôi dữ liệu.",
        ]
    )

    h2("3.4. Giai đoạn 3: Xây dựng đường ống tổng hợp và xác thực tầng Gold")
    p(
        "Mô-đun `src/nyc_taxi/gold_etl.py` (`scripts/run_gold_etl.py`) đọc trực tiếp hai thư mục `accepted` và `rejected` của "
        "tầng Silver theo từng tháng để sinh đồng thời 4 tập dữ liệu Gold Parquet. Điểm nhấn kỹ thuật là cơ chế **giao dịch "
        "xuất bản có hoàn tác (staging & rollback)**: cả 4 bảng đầu ra của một tháng đều được ghi xong vào vùng staging trước "
        "khi thay thế phân vùng đích; nếu bất kỳ bảng nào gặp lỗi trong quá trình ghi đè, hệ thống tự động khôi phục lại toàn bộ "
        "các bảng đã xuất bản trước đó của tháng tương ứng (đã được kiểm chứng bằng unit test giả lập lỗi ghi)."
    )
    p(
        "Song song với ETL, công cụ xác thực độc lập `src/nyc_taxi/gold_validation.py` (`scripts/validate_gold.py`) khởi tạo "
        "phiên Spark riêng để đọc lại toàn bộ tệp Parquet ở cả Silver và Gold, tự động kiểm tra **10 tiêu chí/tháng**: khớp tuyệt "
        "đối lược đồ của cả 4 bảng Gold, tổng `trip_count` của từng bảng nhu cầu khớp số dòng `accepted`, tổng accepted/rejected "
        "và mọi bộ đếm reason codes, anomaly flags, NULL counts cùng tỷ lệ `record_rate` trong `quality_summary` khớp chính xác "
        "với tầng Silver."
    )

    h2("3.5. Giai đoạn 4: Xây dựng ứng dụng trực quan hóa Streamlit & DuckDB")
    p(
        "Ứng dụng web được tách rành mạch thành tầng dữ liệu (`dashboard/data.py`) và tầng giao diện (`dashboard/app.py`):"
    )
    bullets(
        [
            "**Kiểm định lược đồ chủ động:** Trước khi thực thi bất kỳ truy vấn nào, hàm `validate_gold_data()` quét siêu dữ liệu Parquet qua DuckDB để xác nhận đủ 4 tập dữ liệu Gold và khớp kiểu cột; nếu thiếu dữ liệu, giao diện hiển thị thông báo lỗi hướng dẫn khắc phục thay vì crash ứng dụng.",
            "**Truy vấn tối ưu bằng DuckDB:** Sử dụng `read_parquet(..., hive_partitioning=true)` với tham số ràng buộc (parameterized queries) theo tháng, khoảng ngày và quận; các phép cộng nhóm và lọc Top 20 khu vực thực hiện ngay trong DuckDB.",
            "**Bộ đệm và trạng thái rỗng tường minh:** Các hàm tải dữ liệu gắn `@st.cache_data(ttl=300)` kèm đầy đủ khóa bộ lọc. Khi người dùng chọn tổ hợp tháng và khoảng ngày không giao nhau (ví dụ tháng 1 nhưng chọn ngày trong tháng 2), ứng dụng hiển thị trạng thái rỗng rõ ràng và không báo lỗi.",
        ]
    )

    h2("3.6. Kết luận chương 3")
    p(
        "Chương 3 đã trình bày đầy đủ quy trình triển khai 4 giai đoạn từ thiết lập hạ tầng Docker Compose đến thu thập dữ liệu, "
        "xây dựng pipeline Silver/Gold có khả năng tái chạy an toàn và hoàn thiện Dashboard Streamlit–DuckDB. Chương 4 tiếp theo "
        "sẽ báo cáo toàn bộ kết quả kiểm thử, phân tích dữ liệu năm 2024 và thực nghiệm đo lường hiệu năng thu được từ hệ thống thực."
    )

    # ------------------------------------------------------------------
    # CHƯƠNG 4
    # ------------------------------------------------------------------
    h1("CHƯƠNG 4. KẾT QUẢ THỰC NGHIỆM, PHÂN TÍCH DỮ LIỆU VÀ ĐÁNH GIÁ")
    h2("4.1. Kết quả kiểm thử tự động và xác thực hệ thống")
    p(
        "Trước khi tổng hợp kết quả phân tích, toàn bộ đường ống xử lý, kịch bản benchmark và lớp truy vấn Dashboard đều được "
        "kiểm chứng bằng bộ kiểm thử tự động `unittest` cùng các phiên chạy xác thực trực tiếp trên dữ liệu thật. Trong lần chạy "
        "xác minh trực tiếp của phiên hoàn thiện báo cáo (ngày 27/11/2026), cả hai container `spark` và `dashboard` đều vận hành "
        "ổn định: bộ kiểm thử trong container `spark` phát hiện 23 bài kiểm thử với **18/18 bài Spark đạt PASS** trong 36,245 giây "
        "(5 bài kiểm thử của Dashboard được chủ động đánh dấu `SKIP` bên trong Spark do thư viện DuckDB/Streamlit được cô lập sang "
        "image `dashboard`), và chính **5/5 bài kiểm thử Dashboard đạt PASS** trong 0,711 giây bên trong container `dashboard`. "
        "Ngoài ra, phép chạy xác thực độc lập `validate_gold.py --month 1` trên Spark đạt **PASS trong 8,931 giây**, tái khẳng định "
        "tính nhất quán của dữ liệu Gold hiện hành. Bảng 4.1 tổng hợp đầy đủ kết quả kiểm thử qua các giai đoạn."
    )
    table(
        "Bảng 4.1",
        "Tổng hợp kết quả kiểm thử tự động và xác thực hệ thống",
        ["Hạng mục kiểm thử", "Phạm vi kiểm tra", "Kết quả thực tế", "Bằng chứng lưu trữ"],
        [
            ["Thu thập & hồ sơ nguồn", "Hash SHA-256, kích thước, schema 19 cột, 265 zone", "5/5 PASS (41.169.720 dòng)", "`results/logs/phase1_tests.log`"],
            ["Silver ETL & đọc lại độc lập", "Quy tắc làm sạch, đối soát 12 tháng, tái chạy staging", "7/7 PASS; 12/12 tháng khớp", "`phase2_silver_validation.json`"],
            ["Gold ETL & đọc lại độc lập", "Schema 4 bảng, rollback lỗi ghi, 10 tiêu chí/tháng", "9/9 PASS; 12/12 tháng PASS (76,519 s)", "`phase3_gold_validation.json`"],
            ["Benchmark hiệu năng", "Cửa sổ 1/3/6/12 tháng & đối chiếu Parquet–CSV 3 cặp", "18/18 PASS; 3/3 cặp bằng nhau", "`phase4_tests.log`; `phase4_*.json`"],
            ["Dashboard (dữ liệu & UI)", "Kiểm định schema, bộ lọc, empty state, HTTP 200 live", "5/5 PASS (0,711 s); 3/3 tab live OK", "`phase5_dashboard_tests.log`"],
            ["Chạy xác minh hồi quy trực tiếp", "Chạy lại toàn bộ suite Spark + Dashboard + Gold M01", "18 PASS (5 SKIP) Spark; 5/5 Dashboard; Val M01 PASS", "Xác minh trực tiếp ngày 27/11/2026"],
        ],
        [3.6, 5.1, 3.8, 3.5],
    )

    h2("4.2. Kết quả đối soát và phân tích chất lượng dữ liệu năm 2024 (RQ3)")
    p(
        "Quá trình xử lý Silver ETL toàn năm 2024 trên Spark `local[4]` hoàn thành trong **957,174 giây** (15 phút 57,174 giây), "
        "tạo ra **1.091.910.157 bytes** (~1,09 GB) dữ liệu Parquet cho tập `accepted` và **1.076.271 bytes** (~1,08 MB) cho tập "
        "`rejected`. Phép đối soát bản ghi khớp chính xác tuyệt đối trên cả 12 tháng: "
        f"**{fmt_int(SILVER['source_rows'])} dòng nguồn = {fmt_int(SILVER['accepted_rows'])} accepted (99,9662%) + "
        f"{fmt_int(SILVER['rejected_rows'])} quarantine (0,0338%)**. Toàn bộ 100% bản ghi accepted đều ánh xạ đầy đủ tên khu vực "
        "đón và trả khách từ bảng lookup. Bảng 4.2 thống kê kết quả đối soát chi tiết theo từng tháng."
    )
    month_rows = []
    null_map = {
        r["source_month"]: r
        for r in ANALYTICS["monthly_quality"]
        if r["quality_category"] == "accepted_null_values"
    }
    for mr in SILVER["month_reports"]:
        m = int(mr["source_month"])
        nr = null_map[m]
        month_rows.append(
            [
                f"2024-{m:02d}",
                fmt_int(mr["source_rows"]),
                fmt_int(mr["accepted_rows"]),
                fmt_int(mr["rejected_rows"]),
                fmt_int(mr["exact_duplicate_rows"]),
                fmt_pct(nr["record_rate"], 2),
            ]
        )
    month_rows.append(
        [
            "**Tổng cả năm**",
            f"**{fmt_int(SILVER['source_rows'])}**",
            f"**{fmt_int(SILVER['accepted_rows'])}**",
            f"**{fmt_int(SILVER['rejected_rows'])}**",
            f"**{fmt_int(SILVER['exact_duplicate_rows'])}**",
            "**9,94%**",
        ]
    )
    table(
        "Bảng 4.2",
        "Kết quả đối soát dữ liệu Raw → Silver và tỷ lệ NULL 5 trường tùy chọn theo 12 tháng năm 2024",
        ["Tháng", "Số dòng nguồn", "Accepted Silver", "Quarantine", "Trùng lặp dư", "Tỷ lệ NULL (5 cột)"],
        month_rows,
        [2.2, 3.0, 3.0, 2.4, 2.4, 3.0],
    )
    figure(
        "Hình 4.1",
        "Đối soát số lượng bản ghi Raw → Silver năm 2024 và biến động tỷ lệ NULL theo tháng",
        "fig_4_1",
        "Nguồn: `results/metrics/phase2_silver_etl.json` và `results/metrics/gold_analytics_summary_2024.json`.",
        width_cm=15.4,
    )
    p(
        "Phân tích sâu các nguyên nhân chất lượng tại Bảng 4.3 và Hình 4.1 rút ra ba phát hiện đáng chú ý: "
        "(1) Trong 13.934 bản ghi bị cách ly, **96,96%** (13.510 dòng) bắt nguồn từ lỗi thời lượng chuyến không dương "
        "(`NONPOSITIVE_TRIP_DURATION`), trong đó tháng 11 có lượng quarantine tăng vọt lên **1.911 dòng** (cao nhất năm, nhiều "
        "khả năng liên quan tới thời điểm lùi đồng hồ hết giờ mùa hè DST đầu tháng 11); 420 dòng có mốc đón ngoài tháng nguồn "
        "và chỉ 4 bản sao trùng lặp tuyệt đối. "
        "(2) Trên tập accepted, hai nhóm cờ bất thường lớn nhất là chuyến có quãng đường bằng 0 (**765.175 dòng**, 1,86%) và "
        "chuyến có cước đồng hồ âm (**730.965 dòng**, 1,78%) / tổng tiền âm (**609.298 dòng**, 1,48%); trong khi đó chỉ có 1.612 "
        "chuyến vượt 100 dặm và 233 chuyến dài hơn 24 giờ. "
        "(3) Năm cột tùy chọn (`passenger_count`, `ratecode_id`, `store_and_fwd_flag`, `congestion_surcharge`, `airport_fee`) "
        "luôn khuyết đồng thời trên đúng **4.089.638 bản ghi accepted** (**9,9370%**) và **1.594 bản ghi rejected** (11,4396%), "
        "với tỷ lệ biến động mạnh theo thời gian từ mức thấp 4,73% (tháng 1) lên đỉnh **13,32%** vào tháng 9 — dấu hiệu đặc trưng "
        "của một luồng dữ liệu nhà cung cấp không ghi nhận đồng thời nhóm trường này."
    )
    table(
        "Bảng 4.3",
        "Thống kê chi tiết lý do quarantine và cờ bất thường (anomaly flags) toàn năm 2024",
        ["Nhóm phân loại", "Mã chất lượng", "Số lượt ghi nhận", "Mẫu số áp dụng", "Tỷ lệ (%)"],
        [
            ["Lý do quarantine", "`NONPOSITIVE_TRIP_DURATION`", fmt_int(reasons["NONPOSITIVE_TRIP_DURATION"]), fmt_int(SILVER["rejected_rows"]), "96,9571%"],
            ["Lý do quarantine", "`PICKUP_OUTSIDE_SOURCE_MONTH`", fmt_int(reasons["PICKUP_OUTSIDE_SOURCE_MONTH"]), fmt_int(SILVER["rejected_rows"]), "3,0142%"],
            ["Lý do quarantine", "`DUPLICATE_EXACT`", fmt_int(reasons["DUPLICATE_EXACT"]), fmt_int(SILVER["rejected_rows"]), "0,0287%"],
            ["Cờ bất thường (accepted)", "`ZERO_TRIP_DISTANCE`", fmt_int(flags["ZERO_TRIP_DISTANCE"]), fmt_int(total_acc), "1,8592%"],
            ["Cờ bất thường (accepted)", "`NEGATIVE_FARE_AMOUNT`", fmt_int(flags["NEGATIVE_FARE_AMOUNT"]), fmt_int(total_acc), "1,7761%"],
            ["Cờ bất thường (accepted)", "`NEGATIVE_TOTAL_AMOUNT`", fmt_int(flags["NEGATIVE_TOTAL_AMOUNT"]), fmt_int(total_acc), "1,4805%"],
            ["Cờ bất thường (accepted)", "`TRIP_DISTANCE_OVER_100_MILES`", fmt_int(flags["TRIP_DISTANCE_OVER_100_MILES"]), fmt_int(total_acc), "0,0039%"],
            ["Cờ bất thường (accepted)", "`TRIP_DURATION_OVER_24_HOURS`", fmt_int(flags["TRIP_DURATION_OVER_24_HOURS"]), fmt_int(total_acc), "0,0006%"],
        ],
        [3.1, 5.4, 2.6, 2.6, 2.3],
    )
    p(
        "Từ tầng Silver, đường ống Gold ETL toàn năm hoàn thành trong **281,361 giây** (4 phút 41,361 giây), cô đọng 41,16 triệu "
        "chuyến đi thành **2.527.586 dòng tổng hợp** với tổng dung lượng chỉ **104.445.426 bytes** (~104,45 MB — giảm hơn 10 lần "
        "so với tầng Silver), như thống kê tại Bảng 4.4 và Hình 4.2."
    )
    table(
        "Bảng 4.4",
        "Tổng hợp quy mô và dung lượng lưu trữ bốn tập dữ liệu tầng Gold năm 2024",
        ["Tập dữ liệu Gold", "Đơn vị hạt (Grain)", "Số dòng Parquet", "Dung lượng (bytes)", "Tổng trip_count"],
        [
            ["`demand_by_time`", "Tháng + ngày/giờ/thứ đón", fmt_int(gold_rows["demand_by_time"]), fmt_int(gold_bytes["demand_by_time"]), fmt_int(total_acc)],
            ["`demand_by_pickup_zone`", "Thời gian + khu vực đón", fmt_int(gold_rows["demand_by_pickup_zone"]), fmt_int(gold_bytes["demand_by_pickup_zone"]), fmt_int(total_acc)],
            ["`demand_by_dropoff_zone`", "Thời gian đón + khu vực trả", fmt_int(gold_rows["demand_by_dropoff_zone"]), fmt_int(gold_bytes["demand_by_dropoff_zone"]), fmt_int(total_acc)],
            ["`quality_summary`", "Tháng + danh mục + mã", fmt_int(gold_rows["quality_summary"]), fmt_int(gold_bytes["quality_summary"]), "Không áp dụng"],
            ["**Tổng cộng tầng Gold**", "Nhiều grain độc lập", f"**{fmt_int(sum(gold_rows.values()))}**", f"**{fmt_int(sum(gold_bytes.values()))}**", "Không cộng chồng"],
        ],
        [4.2, 3.8, 2.5, 2.8, 2.7],
    )
    figure(
        "Hình 4.2",
        "Quy mô số hàng của bốn tập dữ liệu tầng Gold theo thang logarit",
        "fig_4_2",
        "Nguồn: `results/metrics/phase3_gold_etl.json`.",
        width_cm=14.4,
    )

    h2("4.3. Kết quả phân tích nhu cầu NYC Yellow Taxi năm 2024 (RQ1 & RQ2)")
    p(
        "Truy vấn trực tiếp tầng Gold bằng DuckDB cho thấy toàn năm 2024 (366 ngày) ghi nhận **41.155.786 chuyến hợp lệ**, "
        "tổng số hành khách được khai báo đạt **49.447.433 lượt** (chưa gồm ~9,94% chuyến khuyết trường `passenger_count`). "
        "Ở góc độ chỉ số vận hành trung bình trên mỗi chuyến (tính trên toàn bộ bản ghi accepted bao gồm cả các chuyến gắn cờ "
        "ngoại lai): thời lượng trung bình là **17,47 phút**, quãng đường trung bình là **4,98 dặm**, giá cước đồng hồ trung bình "
        "là **19,27 USD**, tiền tip qua thẻ trung bình là **3,31 USD** (chưa tính tiền mặt) và tổng số tiền ghi nhận trung bình "
        "là **27,83 USD/chuyến**."
    )

    h3("4.3.1. Xu hướng nhu cầu theo tháng, ngày, khung giờ và thứ trong tuần (RQ1)")
    p(
        "**Biến động theo tháng và ngày (Hình 4.3):** Nhu cầu taxi thể hiện tính mùa vụ hai đỉnh rõ nét. Đỉnh lớn nhất rơi vào "
        "mùa thu – cuối năm, dẫn đầu là **Tháng 10** với **3.832.727 chuyến** (trung bình **123.636 chuyến/ngày**), tiếp theo là "
        "**Tháng 5** (**3.722.653 chuyến**, đỉnh mùa xuân) và **Tháng 12** (**3.667.114 chuyến**). Ngược lại, hai đáy nhu cầu rơi "
        "vào mùa đông đầu năm (**Tháng 1**: 2.963.736 chuyến, 95.604 chuyến/ngày) và kỳ nghỉ hè (**Tháng 8**: 2.978.114 chuyến, "
        "96.068 chuyến/ngày). Ở mức ngày đơn lẻ, ba ngày cao điểm nhất năm đều tập trung vào giữa tháng 12 mùa lễ hội là "
        "**13/12/2024** (**159.805 chuyến**), **14/12/2024** (159.121 chuyến) và **12/12/2024** (156.769 chuyến); trong khi hai "
        "ngày thấp điểm nhất trùng khớp với hai ngày lễ lớn là Lễ Giáng sinh **25/12/2024** (**54.755 chuyến**) và Quốc khánh "
        "Hoa Kỳ **04/07/2024** (**61.799 chuyến**)."
    )
    figure(
        "Hình 4.3",
        "Biến động nhu cầu NYC Yellow Taxi theo 12 tháng và trung bình chuyến/ngày năm 2024",
        "fig_4_3",
        "Nguồn: Truy vấn trực tiếp `data/gold/demand_by_time` qua DuckDB (`gold_analytics_summary_2024.json`).",
        width_cm=15.0,
    )
    p(
        "**Biến động theo khung giờ và thứ trong tuần (Hình 4.4):** Đường cong nhu cầu theo giờ chạm đáy vào lúc rạng sáng "
        "**04:00–04:59** (**243.689 chuyến**), tăng dốc mạnh từ 06:00 đến 09:00, duy trì đà tăng liên tục suốt buổi chiều và "
        "đạt đỉnh cao nhất vào khung giờ tan tầm tối **18:00–18:59** với **2.954.934 chuyến** (chiếm **7,18%** tổng lưu lượng cả năm), "
        "kế đến là 17:00–17:59 (2.812.431 chuyến) và 19:00–19:59 (2.597.493 chuyến). Một quy luật thú vị là quãng đường trung bình "
        "lại đạt mức cao bất thường vào sáng sớm 04:00–07:00 (đỉnh **20,52 dặm** lúc 05:00), phản ánh tỷ trọng cao của các chuyến "
        "di chuyển đường dài ra sân bay khi mật độ chuyến nội đô thấp. Theo thứ trong tuần, nhu cầu tăng dần từ đầu tuần "
        "(**Thứ Hai** thấp nhất: 5.112.032 chuyến, TB 96.453 chuyến/ngày) đến cao điểm **Thứ Năm** (**6.426.027 chuyến**, TB "
        "123.577 chuyến/ngày) và duy trì rất cao vào **Thứ Bảy** (**6.229.737 chuyến**, TB 119.803 chuyến/ngày) trước khi giảm "
        "vào Chủ Nhật (5.270.516 chuyến)."
    )
    figure(
        "Hình 4.4",
        "Phân bố nhu cầu NYC Yellow Taxi theo giờ trong ngày (0–23h) và theo thứ trong tuần",
        "fig_4_4",
        "Nguồn: Truy vấn trực tiếp `data/gold/demand_by_time` qua DuckDB (`gold_analytics_summary_2024.json`).",
        width_cm=15.4,
    )

    h3("4.3.2. Phân bố không gian theo quận và Top 10 khu vực đón/trả khách (RQ2)")
    p(
        "Kết quả tổng hợp từ `demand_by_pickup_zone` và `demand_by_dropoff_zone` tại Bảng 4.5 cho thấy sự tập trung không gian "
        "cực kỳ cao tại trung tâm **Manhattan** với **88,42%** lượt đón khách và **88,98%** lượt trả khách. Tuy nhiên, sự bất đối "
        "xứng giữa chiều đi và chiều về ở các quận ngoại vi rất rõ rệt: **Queens** chiếm **9,44%** lượt đón (3.885.316 chuyến — "
        "chủ yếu từ hai sân bay quốc tế JFK và LaGuardia) nhưng chỉ nhận **5,18%** lượt trả; trái lại, **Brooklyn** chỉ có "
        "1,46% lượt đón (599.510 chuyến) nhưng tiếp nhận tới **4,05%** lượt trả (1.666.999 chuyến — gấp gần 2,8 lần chiều đón), "
        "phản ánh luồng di chuyển lớn từ Manhattan và các sân bay về khu dân cư Brooklyn."
    )
    borough_rows = []
    for r in pu_b:
        bname = r["borough"]
        pt = r["trips"]
        dt = do_b_map.get(bname, 0)
        borough_rows.append(
            [
                bname,
                fmt_int(pt),
                fmt_pct(pt / total_acc, 2),
                fmt_int(dt),
                fmt_pct(dt / total_acc, 2),
            ]
        )
    table(
        "Bảng 4.5",
        "Phân bố số chuyến đón và trả khách theo quận (Borough) năm 2024",
        ["Quận / Khu vực (Borough)", "Số chuyến đón", "Tỷ trọng đón", "Số chuyến trả", "Tỷ trọng trả"],
        borough_rows,
        [4.4, 3.1, 2.7, 3.1, 2.7],
    )
    p(
        "Ở cấp độ khu vực chi tiết (Hình 4.5 và Bảng 4.6), **JFK Airport (Queens)** đứng đầu toàn thành phố về lượt đón khách "
        "với **1.989.281 chuyến** (trung bình **15,54 dặm**, **43,28 phút** và **76,54 USD/chuyến**), theo sát là hai trung tâm "
        "thương mại – dân cư sầm uất của Manhattan gồm **Upper East Side South** (1.914.988 chuyến; TB 2,12 dặm; 20,46 USD) và "
        "**Midtown Center** (1.914.217 chuyến). Sân bay **LaGuardia Airport (Queens)** cũng góp mặt ở vị trí thứ 9 với 1.295.093 "
        "chuyến (TB 9,61 dặm; 66,46 USD). Trong khi đó, cả **10/10 khu vực trả khách đông nhất** đều nằm trong nội đô Manhattan, "
        "dẫn đầu bởi **Upper East Side North** (1.793.088 chuyến), **Upper East Side South** (1.723.732 chuyến) và **Midtown Center** "
        "(1.539.839 chuyến). Lưu ý rằng thứ hạng trả khách phản ánh điểm đến của các chuyến được gom theo khung thời gian đón."
    )
    pu10_rows = []
    for idx, r in enumerate(pu10, start=1):
        pu10_rows.append(
            [
                str(idx),
                r["pickup_zone_name"],
                r["pickup_borough"],
                fmt_int(r["trips"]),
                fmt_dec(r["avg_dist"], 2),
                fmt_dec(r["avg_dur"], 2),
                fmt_dec(r["avg_total"], 2),
            ]
        )
    table(
        "Bảng 4.6",
        "Top 10 khu vực đón khách (Pickup Zones) và chỉ số vận hành trung bình năm 2024",
        ["Hạng", "Tên khu vực đón (Zone)", "Quận", "Số chuyến", "TB dặm", "TB phút", "TB tổng (USD)"],
        pu10_rows,
        [1.45, 4.75, 2.2, 2.4, 1.6, 1.7, 1.9],
    )
    figure(
        "Hình 4.5",
        "So sánh Top 10 khu vực đón khách (Pickup) và Top 10 khu vực trả khách (Drop-off) năm 2024",
        "fig_4_5",
        "Nguồn: Truy vấn `demand_by_pickup_zone` và `demand_by_dropoff_zone` (`gold_analytics_summary_2024.json`).",
        width_cm=15.6,
    )

    h2("4.4. Kết quả thực nghiệm hiệu năng và so sánh định dạng lưu trữ (RQ4 & RQ5)")
    p(
        "Các thực nghiệm hiệu năng (`scripts/run_experiments.py`) được thiết kế có kiểm soát: chỉ đọc dữ liệu Silver accepted "
        "hiện có và thực thi cùng 3 phép tổng hợp nhu cầu tương đương tầng Gold, tách riêng thời gian khởi động Spark/JVM và thời "
        "gian chuẩn bị dữ liệu khỏi thời gian đo chính thức. Mỗi cấu hình chạy **3 lần lặp** trong cùng cấu hình container "
        "4 CPU / 8 GiB RAM (`local[4]`, `driver.memory=4g`, `shuffle.partitions=8`, AQE=true, lưu trung gian `DISK_ONLY`). "
        "Do bộ nhớ đệm trang của hệ điều hành (OS page cache) không được làm sạch giữa các lần chạy, các giá trị đo được phản "
        "ánh hành vi thực tế của môi trường cục bộ đơn máy và không dùng để suy diễn khả năng mở rộng cụm nhiều máy."
    )

    h3("4.4.1. Thí nghiệm 1: Mở rộng quy mô cửa sổ 1, 3, 6 và 12 tháng (RQ4)")
    p(
        "Chuỗi thí nghiệm mở rộng chạy đủ 12 lượt đo (4 cửa sổ × 3 lần lặp) với tổng thời gian bộ thí nghiệm 760,726 giây (thời gian "
        "khởi động Spark đo riêng là 5,391 giây). Kết quả chi tiết được trình bày trong Bảng 4.7 và Hình 4.6."
    )
    sc_file_counts = {run["workload"]: run["input_file_count"] for run in SCALING["runs"]}
    sc_labels = ["1 tháng (T01)", "3 tháng (T01–T03)", "6 tháng (T01–T06)", "12 tháng (Cả năm)"]
    sc_rows = []
    for lbl, r in zip(sc_labels, scaling_runs):
        e = r["elapsed_wall_seconds"]
        fc_in = sc_file_counts[r["workload"]]
        sc_rows.append(
            [
                lbl,
                fmt_int(r["input_rows"]),
                f"{fmt_dec(r['input_bytes']/1e6, 2)} MB ({fc_in} tệp)",
                fmt_int(r["output_rows"]),
                fmt_dec(e["median"], 3),
                f"{fmt_dec(e['min'], 3)} – {fmt_dec(e['max'], 3)}",
            ]
        )
    table(
        "Bảng 4.7",
        "Kết quả thực nghiệm mở rộng cửa sổ 1, 3, 6 và 12 tháng trên Spark local[4] (n = 3)",
        ["Cửa sổ dữ liệu", "Số dòng đầu vào", "Dung lượng (số tệp)", "Số dòng đầu ra", "Median (s)", "Min – Max (s)"],
        sc_rows,
        [2.9, 2.6, 3.1, 2.5, 2.1, 2.8],
    )
    figure(
        "Hình 4.6",
        "Thời gian xử lý trung vị (median) và biên độ min–max theo số tháng trên Spark local[4]",
        "fig_4_6",
        "Nguồn: `results/metrics/phase4_scaling_experiment.json` (3 lần lặp mỗi cửa sổ).",
        width_cm=14.6,
    )
    p(
        "Khi số lượng bản ghi đầu vào tăng **13,89 lần** (từ 2,96 triệu lên 41,16 triệu dòng), thời gian xử lý trung vị chỉ "
        "tăng **6,50 lần** (từ **18,229 giây** lên **118,400 giây**), nhờ chi phí cố định khởi tạo kế hoạch truy vấn và lịch "
        "thực thi trên mỗi lần chạy được phân bổ trên khối lượng dữ liệu lớn hơn. Tại cửa sổ 1 tháng và 12 tháng, lần lặp đầu "
        "tiên dài hơn rõ rệt (29,078 giây và 145,552 giây) so với hai lần sau do hiệu ứng làm nóng JVM JIT và OS page cache."
    )

    h3("4.4.2. Thí nghiệm 2: So sánh Projected Parquet và CSV trên tháng 01/2024 (RQ5)")
    p(
        "Để bảo đảm công bằng tuyệt đối, cả hai đầu vào tạm (Parquet và CSV) đều được trích xuất từ cùng phép chiếu **17 cột** "
        "cần cho 3 bảng nhu cầu của tháng 01/2024 (2.963.736 dòng, 4 tệp phân vùng mỗi định dạng). Đầu vào CSV sử dụng lược đồ "
        "tường minh (`inferSchema=false`) nhằm tránh bất lợi do quét dữ liệu hai lần. Thời gian chuẩn bị hai định dạng (23,689 giây) "
        "và khởi động Spark (5,239 giây) được báo cáo tách biệt. Bảng 4.8 và Hình 4.7 trình bày kết quả 3 cặp lần chạy."
    )
    table(
        "Bảng 4.8",
        "So sánh Projected Parquet và CSV trên cùng 17 cột tháng 01/2024 (3 cặp lặp)",
        ["Tiêu chí đo lường", "Projected Parquet", "CSV (schema tường minh)", "Nhận xét đối chiếu"],
        [
            ["Dung lượng đầu vào", f"{fmt_int(fp['input_bytes'])} B (37,95 MB)", f"{fmt_int(fc['input_bytes'])} B (356,78 MB)", "CSV lớn hơn **9,40 lần** so với Parquet"],
            ["Số dòng / số tệp đầu vào", "2.963.736 dòng / 4 tệp", "2.963.736 dòng / 4 tệp", "Đầu vào đồng nhất hoàn toàn"],
            ["Thời gian đọc median (s)", fmt_dec(fp["input_load_seconds"]["median"], 3), fmt_dec(fc["input_load_seconds"]["median"], 3), "Parquet đọc nhanh hơn **2,18 lần**"],
            ["Tổng hợp & ghi median (s)", fmt_dec(fp["aggregation_write_seconds"]["median"], 3), fmt_dec(fc["aggregation_write_seconds"]["median"], 3), "Tương đương nhau (~8,5–8,6 s)"],
            ["Tổng workload median (s)", fmt_dec(fp["elapsed_wall_seconds"]["median"], 3), fmt_dec(fc["elapsed_wall_seconds"]["median"], 3), "Parquet nhanh hơn **21,25%** tổng thời gian"],
            ["Đối soát kết quả tổng hợp", "3/3 cặp PASS (0 dòng lệch)", "3/3 cặp PASS (0 dòng lệch)", "Schema, số hàng và giá trị đo khớp tuyệt đối"],
        ],
        [3.8, 3.8, 3.8, 4.6],
    )
    figure(
        "Hình 4.7",
        "So sánh dung lượng input, thời gian đọc và tổng thời gian workload giữa Parquet và CSV",
        "fig_4_7",
        "Nguồn: `results/metrics/phase4_format_comparison.json` (3 cặp chạy trên tháng 01/2024).",
        width_cm=15.4,
    )
    p(
        "Số liệu thực nghiệm khẳng định lợi thế thực chất của Parquet trên bài toán này: dung lượng lưu trữ nhỏ hơn **9,40 lần** "
        "(37,95 MB so với 356,78 MB), giúp thời gian đọc dữ liệu giảm hơn một nửa (3,207 giây so với 6,989 giây) và rút ngắn "
        "tổng thời gian workload từ 18,364 giây xuống còn 14,461 giây trong khi cho kết quả tổng hợp trùng khớp hoàn toàn ở cả "
        "3/3 cặp chạy. Pha tổng hợp và ghi (aggregation/write) xấp xỉ nhau (~8,5 giây) vì sau khi nạp vào khung dữ liệu nội bộ, "
        "chi phí shuffle và tính toán thống kê là như nhau."
    )

    h2("4.5. Kết quả trực quan hóa trên Dashboard tương tác Streamlit")
    p(
        "Ứng dụng Dashboard hoạt động ổn định tại địa chỉ `http://localhost:8501` trong container riêng (HTTP 200). Các hình "
        "từ Hình 4.8 đến Hình 4.11 được chụp trực tiếp ở độ phân giải màn hình rộng (1440×900) từ ứng dụng đang vận hành trên "
        "dữ liệu Gold thực tế năm 2024:"
    )
    figure(
        "Hình 4.8",
        "Giao diện thực tế Dashboard Streamlit — Tab Tổng quan nhu cầu (KPI, biểu đồ ngày và giờ)",
        "fig_4_8",
        "Nguồn: Chụp trực tiếp ứng dụng tại `http://localhost:8501` (`results/screenshots/dashboard_live_overview.png`).",
        width_cm=15.4,
        framed=True,
    )
    figure(
        "Hình 4.9",
        "Giao diện thực tế Dashboard Streamlit — Tab Phân tích khu vực (Top 20 khu vực đón khách)",
        "fig_4_9",
        "Nguồn: Chụp trực tiếp ứng dụng tại `http://localhost:8501` (`results/screenshots/dashboard_live_zones.png`).",
        width_cm=15.4,
        framed=True,
    )
    figure(
        "Hình 4.10",
        "Giao diện thực tế Dashboard Streamlit — Tab Chất lượng dữ liệu (Accepted, Quarantine và cảnh báo chồng lấp)",
        "fig_4_10",
        "Nguồn: Chụp trực tiếp ứng dụng tại `http://localhost:8501` (`results/screenshots/dashboard_live_quality.png`).",
        width_cm=15.4,
        framed=True,
    )
    figure(
        "Hình 4.11",
        "Giao diện thực tế Dashboard Streamlit — Bảng chi tiết Anomaly flags và tỷ lệ NULL 5 trường tùy chọn",
        "fig_4_11",
        "Nguồn: Chụp trực tiếp ứng dụng tại `http://localhost:8501` (`results/screenshots/dashboard_live_quality_detail.png`).",
        width_cm=15.4,
        framed=True,
    )

    h2("4.6. Khó khăn gặp phải và cách giải quyết")
    bullets(
        [
            "**Tràn bộ nhớ JVM (`OutOfMemoryError`) khi chạy thí nghiệm 12 tháng:** Trong lần thử benchmark đầu tiên với chế độ cache `MEMORY_AND_DISK`, tiến trình JVM hết heap khi xử lý đủ 41,16 triệu dòng trong giới hạn container 8 GiB. **Giải pháp:** Chuyển sang lưu tạm bằng `StorageLevel.DISK_ONLY` kèm `unpersist()` ngay sau mỗi lần lặp; toàn bộ 12 lượt đo hoàn thành ổn định mà không cần nâng trần RAM.",
            "**Lỗi ghi định dạng CSV với cột kiểu mảng:** Cột `quality_flags` ở tầng Silver có kiểu `array<string>`, vốn không được trình ghi CSV hỗ trợ trực tiếp. **Giải pháp:** Chuẩn hóa phép chiếu đúng 17 cột phẳng cần thiết cho 3 bảng nhu cầu và áp dụng chung cho cả hai nhánh Parquet và CSV (đồng thời đánh dấu phiên bản so sánh bất đối xứng trước đó là *SUPERSEDED* và loại khỏi kết luận).",
            "**Tránh ghi đè sai lệch chỉ số tổng hợp khi chạy thí điểm:** Ở giai đoạn đầu, việc chạy lại 1 tháng vô tình ghi đè tệp tổng hợp toàn năm. **Giải pháp:** Tách riêng tên tệp JSON theo phạm vi chạy (`1months` so với toàn năm) và xây dựng cơ chế rollback tự động khi xuất bản Gold.",
        ]
    )

    h2("4.7. Kết luận chương 4")
    p(
        "Chương 4 đã trình bày đầy đủ các bằng chứng thực nghiệm trả lời trọn vẹn cả 5 câu hỏi nghiên cứu RQ1–RQ5: kiểm thử đạt "
        "100% trên cả hai môi trường Spark và Dashboard, đối soát tuyệt đối 41.169.720 bản ghi nguồn, làm rõ quy luật mùa vụ/giờ "
        "cao điểm/bất đối xứng khu vực đón–trả, định lượng lợi thế lưu trữ (9,40×) và tốc độ đọc (2,18×) của Parquet so với CSV, "
        "cũng như minh chứng giao diện Dashboard tương tác thực tế."
    )

    # ------------------------------------------------------------------
    # CHƯƠNG 5
    # ------------------------------------------------------------------
    h1("CHƯƠNG 5. KẾT LUẬN VÀ HƯỚNG PHÁT TRIỂN")
    h2("5.1. Kết quả đạt được")
    p(
        "Đồ án đã hoàn thiện một quy trình phân tích dữ liệu lớn khép kín, có thể tái lập và kiểm chứng toàn diện trên tập "
        "dữ liệu thực tế NYC Yellow Taxi năm 2024 với 41.169.720 bản ghi:"
    )
    bullets(
        [
            "Xây dựng thành công đường ống 4 tầng **Raw → Silver → Gold → Serving** chạy ổn định trong Docker Compose với hai container tách biệt tài nguyên.",
            "Thiết lập cơ chế kiểm soát chất lượng minh bạch (quarantine có mã lý do, anomaly flags không mất dữ liệu, bảo toàn NULL) và đối soát chính xác **41.169.720 = 41.155.786 accepted + 13.934 quarantine** trên cả 12 tháng.",
            "Tạo lập và xác thực độc lập 4 tập dữ liệu Gold (2.527.586 dòng, 104,45 MB) đáp ứng đầy đủ các chiều phân tích thời gian, khu vực và chất lượng.",
            "Rút trích các quy luật vận hành có ý nghĩa thực tế (đỉnh tháng 10, đỉnh khung giờ 18h, Thứ Năm cao nhất tuần, Manhattan chiếm ~88,4% chuyến, JFK dẫn đầu điểm đón và luồng trả khách gấp 2,8 lần tại Brooklyn) đồng thời định lượng hiệu năng mở rộng cục bộ và ưu thế của Parquet so với CSV.",
            "Hoàn thiện Dashboard Streamlit tiếng Việt truy vấn trực tiếp Gold qua DuckDB với đầy đủ bộ lọc, cảnh báo ngữ nghĩa và bộ kiểm thử tự động 23 kịch bản (18 Spark + 5 Dashboard).",
        ]
    )

    h2("5.2. Hạn chế của đề tài")
    p("Bên cạnh các kết quả đạt được, báo cáo ghi nhận trung thực những giới hạn kỹ thuật và dữ liệu sau:")
    bullets(
        [
            "**Thực thi cục bộ đơn máy:** Apache Spark chạy ở chế độ `local[4]` trên một máy tính Windows; do đó kết quả benchmark không chứng minh khả năng mở rộng ngang (horizontal scaling) hay chịu lỗi nút trên cụm phân tán đa máy chủ.",
            "**Bộ nhớ đệm hệ điều hành chưa kiểm soát tuyệt đối:** OS page cache không được xóa giữa các lần lặp benchmark, làm kết quả chịu ảnh hưởng một phần từ trạng thái bộ đệm ấm.",
            "**Giới hạn của dữ liệu nguồn TLC:** Dữ liệu chỉ phản ánh các chuyến Yellow Taxi do nhà cung cấp gửi lên (TLC không đảm bảo độ chính xác), không đại diện cho toàn bộ hoạt động đi lại tại NYC; trường `tip_amount` không bao gồm tiền tip tiền mặt; và giấy phép phân phối lại riêng cho tệp dữ liệu gốc chưa được xác nhận nên raw data chỉ lưu cục bộ.",
            "**Chưa có phân tích tuyến đường cặp nguồn–đích (OD-pair):** Tầng Gold tách riêng `demand_by_pickup_zone` và `demand_by_dropoff_zone` nên chưa xếp hạng trực tiếp các tuyến đi–đến cụ thể (ví dụ JFK → Midtown).",
            "**So sánh bằng nhau từng dòng toàn năm khi tái chạy:** Phép so sánh toàn bộ 41 triệu dòng từng ô để chứng minh giống hệt theo byte khi chạy lại trước đó gặp giới hạn Java heap; tính ổn định tái chạy được kiểm chứng qua đối soát số lượng bản ghi và kiểm thử staging/rollback trên tháng 01.",
        ]
    )

    h2("5.3. Hướng nghiên cứu và phát triển tiếp theo")
    bullets(
        [
            "**Mở rộng lên cụm phân tán và tự động điều phối:** Triển khai đường ống trên cụm Spark nhiều nút kết hợp lưu trữ đối tượng (MinIO/S3) hoặc HDFS cùng công cụ điều phối tự động (Apache Airflow) để đánh giá thực chất khả năng mở rộng ngang.",
            "**Bổ sung tầng phân tích tuyến đường OD-pair và dữ liệu đa năm:** Xây dựng thêm bảng Gold `demand_by_od_pair` và mở rộng sang dữ liệu năm 2025 (có kiểm soát trường mới `cbd_congestion_fee`) nhằm đánh giá tác động của phí chống ùn tắc khu vực trung tâm Manhattan.",
            "**Phát triển bài toán dự báo và phát hiện bất thường nâng cao:** Dựa trên chuỗi thời gian sạch tại tầng Gold, áp dụng các mô hình dự báo nhu cầu theo giờ/khu vực hoặc cảnh báo đột biến chất lượng tự động (ví dụ tỷ lệ NULL tăng vọt theo tháng).",
            "**Tự động hóa kiểm thử giao diện (E2E) và xuất báo cáo:** Tích hợp kiểm thử trình duyệt tự động cho Dashboard Streamlit và bổ sung tính năng xuất bảng tổng hợp CSV theo bộ lọc đang chọn.",
        ]
    )

    # ------------------------------------------------------------------
    # TÀI LIỆU THAM KHẢO
    # ------------------------------------------------------------------
    h1("TÀI LIỆU THAM KHẢO")
    refs = [
        "[1] New York City Taxi and Limousine Commission (TLC), “TLC Trip Record Data,” NYC.gov. [Trực tuyến]. Có tại: https://www.nyc.gov/site/tlc/about/tlc-trip-record-data.page (Truy cập ngày 23/11/2026).",
        "[2] New York City Taxi and Limousine Commission (TLC), “Data Dictionary – Yellow Taxi Trip Records,” cập nhật ngày 18/03/2025. [Trực tuyến]. Có tại: https://www.nyc.gov/assets/tlc/downloads/pdf/data_dictionary_trip_records_yellow.pdf",
        "[3] City of New York, “NYC.gov Terms of Use.” [Trực tuyến]. Có tại: https://www.nyc.gov/main/terms-of-use",
        "[4] M. Zaharia et al., “Resilient Distributed Datasets: A Fault-Tolerant Abstraction for In-Memory Cluster Computing,” in Proceedings of the 9th USENIX Symposium on Networked Systems Design and Implementation (NSDI '12), San Jose, CA, 2012, pp. 15–28.",
        "[5] Apache Software Foundation, “Apache Spark Documentation, Version 4.3.0.” [Trực tuyến]. Có tại: https://spark.apache.org/docs/4.3.0/",
        "[6] M. Armbrust, A. Ghodsi, R. Xin, and M. Zaharia, “Lakehouse: A New Generation of Open Platforms that Unify Data Warehousing and Advanced Analytics,” in Proceedings of the 11th Conference on Innovative Data Systems Research (CIDR '21), 2021.",
        "[7] Apache Software Foundation, “Apache Parquet Format Specification & Documentation.” [Trực tuyến]. Có tại: https://parquet.apache.org/docs/",
        "[8] M. Raasveldt and H. Mühleisen, “DuckDB: An Embeddable Analytical Database,” in Proceedings of the 2019 ACM SIGMOD International Conference on Management of Data, Amsterdam, 2019, pp. 1981–1984. Tài liệu Parquet: https://duckdb.org/docs/stable/data/parquet/overview",
        "[9] Snowflake Inc., “Streamlit Documentation.” [Trực tuyến]. Có tại: https://docs.streamlit.io/",
        "[10] Docker Inc., “Docker Compose Documentation.” [Trực tuyến]. Có tại: https://docs.docker.com/compose/",
        "[11] Samsung Innovation Campus, “Big Data Course Curriculum & Technical Lecture Materials,” Samsung Electronics.",
    ]
    for r in refs:
        p(r, indent=False, align="justify")

    # ------------------------------------------------------------------
    # PHỤ LỤC
    # ------------------------------------------------------------------
    h1("PHỤ LỤC. HƯỚNG DẪN TRIỂN KHAI VÀ LỆNH TÁI LẬP HỆ THỐNG")
    p(
        "Toàn bộ quy trình xử lý dữ liệu, kiểm thử và khởi chạy bảng điều khiển được thực thi trong Docker Compose từ thư mục "
        "gốc của dự án mà không yêu cầu cài đặt Python, Java hay Spark trên máy chủ Windows:"
    )
    h2("A.1. Khởi tạo hạ tầng và thu thập dữ liệu nguồn", toc=True)
    code_block(
        [
            "docker compose config --quiet",
            "docker compose up -d",
            "docker compose exec spark python3 /workspace/scripts/acquire_data.py",
            "docker compose exec spark python3 /workspace/src/nyc_taxi/profile_sources.py",
        ]
    )
    h2("A.2. Thực thi đường ống Silver và Gold ETL (thí điểm tháng 01 và toàn năm)", toc=True)
    code_block(
        [
            "# Đường ống Silver",
            "docker compose exec spark python3 /workspace/scripts/run_silver_etl.py --month 1",
            "docker compose exec spark python3 /workspace/scripts/run_silver_etl.py --all",
            "# Đường ống Gold và xác thực đọc lại độc lập",
            "docker compose exec spark python3 /workspace/scripts/run_gold_etl.py --month 1",
            "docker compose exec spark python3 /workspace/scripts/validate_gold.py --month 1",
            "docker compose exec spark python3 /workspace/scripts/run_gold_etl.py --all",
            "docker compose exec spark python3 /workspace/scripts/validate_gold.py --all",
        ]
    )
    h2("A.3. Chạy thực nghiệm hiệu năng, kiểm thử tự động và khởi chạy Dashboard", toc=True)
    code_block(
        [
            "# Thực nghiệm mở rộng và so sánh định dạng (3 lần lặp)",
            "docker compose exec spark python3 /workspace/scripts/run_experiments.py --scaling --repetitions 3",
            "docker compose exec spark python3 /workspace/scripts/run_experiments.py --format-comparison --repetitions 3",
            "# Bộ kiểm thử tự động trên Spark và Dashboard",
            "docker compose exec -T spark python3 -m unittest discover -s /workspace/tests -v",
            "docker compose exec -T dashboard python -m unittest discover -s /app/tests -p test_dashboard_data.py -v",
            "# Khởi động giao diện Streamlit tại http://localhost:8501",
            "docker compose up -d --build dashboard",
        ]
    )

    tables_index = [
        (b["number"], b["title"])
        for b in blocks
        if b["kind"] == "table"
    ]
    figures_index = [
        (b["number"], b["title"])
        for b in blocks
        if b["kind"] == "figure"
    ]
    toc_preview = [
        (b["kind"], b["text"])
        for b in blocks
        if b["kind"] in ("h1", "h2", "h3") and b.get("toc", True)
    ]

    return {
        "abbreviations": abbreviations,
        "blocks": blocks,
        "tables_index": tables_index,
        "figures_index": figures_index,
        "toc_preview": toc_preview,
    }


# ---------------------------------------------------------------------------
# 3. DOCX BUILDER (Vietnamese Academic Template — Times New Roman)
# ---------------------------------------------------------------------------


def _set_cell_shading(cell, fill_hex: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:fill"), fill_hex.replace("#", ""))
    tc_pr.append(shd)


def _set_cell_margins(cell, top=80, start=105, bottom=80, end=105) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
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


def _set_table_borders(table, color_hex: str = "BCC8D4") -> None:
    tbl_pr = table._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), "4")
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), color_hex)
        borders.append(el)
    tbl_pr.append(borders)


def _set_row_header_and_cant_split(row, is_header: bool = False) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    tr_pr.append(OxmlElement("w:cantSplit"))
    if is_header:
        tr_pr.append(OxmlElement("w:tblHeader"))


def _add_cover_page_border(section) -> None:
    sect_pr = section._sectPr
    pg_borders = OxmlElement("w:pgBorders")
    pg_borders.set(qn("w:offsetFrom"), "page")
    pg_borders.set(qn("w:display"), "firstPage")
    for side in ("top", "left", "bottom", "right"):
        b = OxmlElement(f"w:{side}")
        b.set(qn("w:val"), "double")
        b.set(qn("w:sz"), "12")
        b.set(qn("w:space"), "24")
        b.set(qn("w:color"), "162F4A")
        pg_borders.append(b)
    sect_pr.append(pg_borders)


def _set_run_tnr(run, size_pt: float = 13.0, bold: bool = False, italic: bool = False, color_hex: str | None = None) -> None:
    run.font.name = "Times New Roman"
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.insert(0, rfonts)
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rfonts.set(qn(attr), "Times New Roman")
    run.font.size = Pt(size_pt)
    run.bold = bold
    run.italic = italic
    if color_hex:
        run.font.color.rgb = RGBColor.from_string(color_hex.lstrip("#"))


def _add_rich_runs(paragraph, text: str, size_pt: float = 13.0, base_color: str = INK) -> None:
    tokens = re.split(r"(\*\*.*?\*\*|`.*?`|\*.*?\*)", text)
    for tok in tokens:
        if not tok:
            continue
        if tok.startswith("**") and tok.endswith("**"):
            r = paragraph.add_run(tok[2:-2])
            _set_run_tnr(r, size_pt=size_pt, bold=True, color_hex=base_color)
        elif tok.startswith("`") and tok.endswith("`"):
            r = paragraph.add_run(tok[1:-1])
            r.font.name = "Consolas"
            r.font.size = Pt(max(size_pt - 2.0, 9.0))
            r.font.color.rgb = RGBColor.from_string(NAVY.lstrip("#"))
        elif tok.startswith("*") and tok.endswith("*"):
            r = paragraph.add_run(tok[1:-1])
            _set_run_tnr(r, size_pt=size_pt, italic=True, color_hex=base_color)
        else:
            r = paragraph.add_run(tok)
            _set_run_tnr(r, size_pt=size_pt, color_hex=base_color)


def _add_word_toc_field(doc: Document) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(4)
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = 'TOC \\o "1-3" \\h \\z \\u'
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")

    r = p.add_run()
    r._r.append(fld_begin)
    r._r.append(instr)
    r._r.append(fld_sep)
    r_hint = p.add_run("(Nhấp chuột phải và chọn Update Field trong Word/WPS để tự động cập nhật số trang mục lục)")
    _set_run_tnr(r_hint, size_pt=10.5, italic=True, color_hex=MUTED)
    r2 = p.add_run()
    r2._r.append(fld_end)


def _add_footer_page_number(section) -> None:
    section.different_first_page_header_footer = True
    footer = section.footer
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(2)
    r1 = p.add_run("Báo cáo Đồ án Big Data – Samsung Innovation Campus  |  Trang ")
    _set_run_tnr(r1, size_pt=10.0, color_hex=MUTED)
    fld = OxmlElement("w:fldSimple")
    fld.set(qn("w:instr"), "PAGE")
    p._p.append(fld)


def build_docx(model: dict, page_map: dict[str, int] | None = None) -> Path:
    doc = Document()
    sec = doc.sections[0]
    sec.page_width = Cm(21.0)
    sec.page_height = Cm(29.7)
    sec.left_margin = Cm(3.0)
    sec.right_margin = Cm(2.0)
    sec.top_margin = Cm(2.0)
    sec.bottom_margin = Cm(2.0)
    _add_cover_page_border(sec)
    _add_footer_page_number(sec)

    # Configure base styles
    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(13)
    normal.paragraph_format.line_spacing = 1.3
    normal.paragraph_format.space_after = Pt(6)

    for style_name, sz, col in (("Heading 1", 15, NAVY), ("Heading 2", 13.5, NAVY), ("Heading 3", 13, INK)):
        st = doc.styles[style_name]
        st.font.name = "Times New Roman"
        st.font.size = Pt(sz)
        st.font.bold = True
        st.font.color.rgb = RGBColor.from_string(col.lstrip("#"))
        st.paragraph_format.keep_with_next = True
        st.paragraph_format.space_before = Pt(10 if style_name == "Heading 1" else 8)
        st.paragraph_format.space_after = Pt(6)

    # ---- COVER PAGE ----
    def cov_p(text: str, sz: float, bold: bool = False, italic: bool = False, space_before: float = 0, space_after: float = 4, color: str = INK):
        cp = doc.add_paragraph()
        cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        cp.paragraph_format.space_before = Pt(space_before)
        cp.paragraph_format.space_after = Pt(space_after)
        cp.paragraph_format.line_spacing = 1.25
        r = cp.add_run(text)
        _set_run_tnr(r, size_pt=sz, bold=bold, italic=italic, color_hex=color)
        return cp

    cov_p("BỘ GIÁO DỤC VÀ ĐÀO TẠO", 13.5, bold=True, space_before=12, space_after=3, color=NAVY)
    cov_p("CHƯƠNG TRÌNH SAMSUNG INNOVATION CAMPUS (SIC)", 13.5, bold=True, space_after=3, color=NAVY)
    cov_p("KHÓA HỌC BIG DATA", 13, bold=True, space_after=6, color=BLUE)
    cov_p("----------------***----------------", 12, bold=False, space_after=44, color=MUTED)

    cov_p("BÁO CÁO ĐỒ ÁN CUỐI KHÓA", 21, bold=True, space_after=24, color=NAVY)
    cov_p("ĐỀ TÀI:", 14, bold=True, space_after=10, color=INK)
    cov_p(
        "PHÂN TÍCH NHU CẦU VÀ CHẤT LƯỢNG DỮ LIỆU\nNYC YELLOW TAXI NĂM 2024 BẰNG APACHE SPARK",
        16.5,
        bold=True,
        space_after=10,
        color=NAVY,
    )
    cov_p(
        "(Analyzing NYC Yellow Taxi 2024 Demand and Data Quality with Apache Spark)",
        12,
        italic=True,
        space_after=62,
        color=MUTED,
    )

    # Cover metadata borderless table
    meta_t = doc.add_table(rows=4, cols=2)
    meta_t.alignment = WD_TABLE_ALIGNMENT.CENTER
    meta_rows = [
        ("Môn học:", "Big Data – Samsung Innovation Campus"),
        ("Sinh viên thực hiện:", "Phạm Minh Phúc"),
        ("Lớp:", "ACT_01"),
        ("Phạm vi dữ liệu:", "NYC TLC Yellow Taxi (01/2024 – 12/2024)"),
    ]
    for ri, (k, v) in enumerate(meta_rows):
        row = meta_t.rows[ri]
        c0, c1 = row.cells[0], row.cells[1]
        c0.width = Cm(5.6)
        c1.width = Cm(8.6)
        p0 = c0.paragraphs[0]
        p0.paragraph_format.space_after = Pt(5)
        r0 = p0.add_run(k)
        _set_run_tnr(r0, size_pt=13, bold=True, color_hex=INK)
        p1 = c1.paragraphs[0]
        p1.paragraph_format.space_after = Pt(5)
        r1 = p1.add_run(v)
        _set_run_tnr(r1, size_pt=13, bold=False, color_hex=INK)

    cov_p("Hà Nội, năm 2026", 13.5, bold=True, space_before=115, space_after=0, color=NAVY)
    doc.add_page_break()

    # ---- LỜI CẢM ƠN ----
    def front_heading(title: str) -> None:
        fh = doc.add_paragraph()
        fh.alignment = WD_ALIGN_PARAGRAPH.CENTER
        fh.paragraph_format.space_before = Pt(6)
        fh.paragraph_format.space_after = Pt(12)
        fh.paragraph_format.keep_with_next = True
        r = fh.add_run(title)
        _set_run_tnr(r, size_pt=15, bold=True, color_hex=NAVY)

    def body_para(text: str, indent: bool = True, align: str = "justify") -> None:
        bp = doc.add_paragraph()
        bp.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY if align == "justify" else WD_ALIGN_PARAGRAPH.LEFT
        bp.paragraph_format.line_spacing = 1.3
        bp.paragraph_format.space_after = Pt(6)
        if indent:
            bp.paragraph_format.first_line_indent = Cm(0.8)
        _add_rich_runs(bp, text, size_pt=13.0)

    front_heading("LỜI CẢM ƠN")
    body_para(
        "Trong suốt quá trình học tập, nghiên cứu và hoàn thiện đồ án cuối khóa học phần Big Data, em đã nhận được sự quan "
        "tâm, hướng dẫn tận tình và hỗ trợ quý báu từ thầy cô, chương trình đào tạo cùng gia đình và bạn bè."
    )
    body_para(
        "Trước hết, em xin gửi lời cảm ơn chân thành đến chương trình **Samsung Innovation Campus (SIC)** đã mang đến một "
        "môi trường học tập chuyên nghiệp, bài bản và gắn liền với bài toán kỹ thuật dữ liệu thực tế, giúp em tiếp cận có "
        "hệ thống với Apache Spark, kiến trúc dữ liệu phân tầng và kỹ năng kiểm chứng thực nghiệm."
    )
    body_para(
        "Em xin bày tỏ lòng biết ơn sâu sắc tới Quý thầy/cô giảng viên hướng dẫn đã trực tiếp truyền đạt kiến thức nền tảng, "
        "định hướng phạm vi đề tài và đóng góp nhiều nhận xét kỹ thuật quan trọng giúp hệ thống và báo cáo được hoàn thiện chặt chẽ."
    )
    body_para(
        "Do thời gian và tài nguyên phần cứng còn giới hạn trong môi trường máy trạm cục bộ, báo cáo không tránh khỏi những "
        "thiếu sót nhất định. Em rất mong tiếp tục nhận được sự góp ý của Quý thầy/cô để hoàn thiện hơn trong các dự án tương lai."
    )
    sig = doc.add_paragraph()
    sig.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    sig.paragraph_format.space_before = Pt(14)
    _set_run_tnr(sig.add_run("Em xin chân thành cảm ơn!"), size_pt=13, italic=True)
    doc.add_page_break()

    # ---- TÓM TẮT ----
    front_heading("TÓM TẮT")
    body_para(
        "Đồ án xây dựng và kiểm chứng một đường ống xử lý dữ liệu theo lô (batch pipeline) hoàn chỉnh cho tập dữ liệu "
        "**NYC Yellow Taxi năm 2024** do Ủy ban Taxi và Xe Limousine thành phố New York (TLC) công bố, gồm 12 tệp Parquet tháng "
        "(**41.169.720 bản ghi**, 693,00 MB, 19 cột) và bảng tra cứu 265 khu vực taxi. Hệ thống được đóng gói bằng Docker Compose "
        "với hai container tách biệt tài nguyên (`spark` 4 CPU/8 GiB và `dashboard` 1 CPU/2 GiB), vận hành theo kiến trúc 4 tầng "
        "**Raw → Silver → Gold → Serving** sử dụng Apache Spark/PySpark 4.3.0 (`local[4]`), Apache Parquet, DuckDB và Streamlit."
    )
    body_para(
        "Tại tầng Silver, toàn bộ **41.169.720 bản ghi nguồn** được đối soát chính xác thành **41.155.786 bản ghi hợp lệ (accepted, 99,966%)** "
        "và **13.934 bản ghi cách ly (quarantine, 0,034%)** kèm đầy đủ mã lỗi (96,96% do thời lượng không dương); năm trường tùy "
        "chọn được bảo toàn giá trị NULL (9,937% trên accepted) và các trường hợp ngoại lai được gắn 5 nhóm cờ bất thường mà không "
        "bị xóa im lặng. Tầng Gold tổng hợp thành 4 tập dữ liệu Parquet (2.527.586 dòng, 104,45 MB) đã qua xác thực đọc lại độc lập "
        "12/12 tháng. Phân tích dữ liệu thực tế cho thấy đỉnh nhu cầu rơi vào tháng 10 (3,83 triệu chuyến), khung giờ 18:00–18:59 "
        "(2,95 triệu chuyến), Thứ Năm (6,43 triệu chuyến); Manhattan chiếm 88,42% lượt đón và JFK Airport dẫn đầu với 1,99 triệu lượt."
    )
    body_para(
        "Thực nghiệm hiệu năng trên Spark `local[4]` (3 lần lặp) ghi nhận thời gian trung vị tăng từ **18,229 giây** (1 tháng) "
        "lên **118,400 giây** (12 tháng). Trên cùng phép chiếu 17 cột tháng 01/2024, định dạng Parquet nhỏ hơn CSV **9,40 lần** "
        "(37,95 MB so với 356,78 MB), đọc nhanh hơn **2,18 lần** (3,207 s so với 6,989 s) và giảm 21,25% tổng thời gian workload "
        "với 3/3 cặp kết quả khớp tuyệt đối. Báo cáo cũng trình bày trung thực các giới hạn về môi trường đơn máy, bộ đệm hệ điều "
        "hành, độ phủ tiền tip tiền mặt và phạm vi dữ liệu TLC."
    )
    kw = doc.add_paragraph()
    kw.paragraph_format.space_before = Pt(8)
    _add_rich_runs(
        kw,
        "**Từ khóa:** Dữ liệu lớn (Big Data); Apache Spark; PySpark; Apache Parquet; Kiến trúc Medallion; Chất lượng dữ liệu; NYC Yellow Taxi; DuckDB; Streamlit.",
        size_pt=12.5,
    )
    doc.add_page_break()

    # ---- MỤC LỤC ----
    front_heading("MỤC LỤC")
    _add_word_toc_field(doc)
    for kind, txt in model["toc_preview"]:
        tp = doc.add_paragraph()
        tp.paragraph_format.space_after = Pt(2)
        tp.paragraph_format.line_spacing = 1.15
        left_cm = 0.0 if kind == "h1" else (0.7 if kind == "h2" else 1.4)
        tp.paragraph_format.left_indent = Cm(left_cm)
        pg = f" — tr. {page_map[txt]}" if (page_map and txt in page_map) else ""
        r = tp.add_run(f"{txt}{pg}")
        _set_run_tnr(r, size_pt=12.0 if kind == "h1" else 11.5, bold=(kind == "h1"))
    doc.add_page_break()

    # Helper to render clean Word tables
    def add_docx_table(headers: list[str], rows: list[list[str]], widths_cm: list[float], caption: str | None = None):
        if caption:
            cp = doc.add_paragraph()
            cp.alignment = WD_ALIGN_PARAGRAPH.CENTER
            cp.paragraph_format.space_before = Pt(6)
            cp.paragraph_format.space_after = Pt(4)
            cp.paragraph_format.keep_with_next = True
            _set_run_tnr(cp.add_run(caption), size_pt=11.5, bold=True, italic=True, color_hex=NAVY)
        t = doc.add_table(rows=1 + len(rows), cols=len(headers))
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        t.autofit = False
        _set_table_borders(t)
        all_rows = [headers, *rows]
        for ri, row_data in enumerate(all_rows):
            row = t.rows[ri]
            _set_row_header_and_cant_split(row, is_header=(ri == 0))
            for ci, val in enumerate(row_data):
                cell = row.cells[ci]
                cell.width = Cm(widths_cm[ci])
                cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                _set_cell_margins(cell, top=65, start=85, bottom=65, end=85)
                if ri == 0:
                    _set_cell_shading(cell, NAVY)
                elif ri % 2 == 0:
                    _set_cell_shading(cell, LIGHT_BG)
                cp = cell.paragraphs[0]
                cp.paragraph_format.space_before = Pt(1)
                cp.paragraph_format.space_after = Pt(1)
                cp.paragraph_format.line_spacing = 1.12
                cp.alignment = WD_ALIGN_PARAGRAPH.CENTER if ri == 0 else WD_ALIGN_PARAGRAPH.LEFT
                if ri == 0:
                    _set_run_tnr(cp.add_run(str(val)), size_pt=10.5, bold=True, color_hex=WHITE)
                else:
                    _add_rich_runs(cp, str(val), size_pt=10.5, base_color=INK)
        sp = doc.add_paragraph()
        sp.paragraph_format.space_after = Pt(4)

    # ---- DANH MỤC CÁC TỪ VIẾT TẮT ----
    front_heading("DANH MỤC CÁC TỪ VIẾT TẮT")
    add_docx_table(
        ["Từ viết tắt", "Thuật ngữ tiếng Anh", "Giải thích tiếng Việt"],
        model["abbreviations"],
        [2.6, 5.4, 8.0],
    )
    doc.add_page_break()

    # ---- DANH MỤC CÁC BẢNG BIỂU ----
    front_heading("DANH MỤC CÁC BẢNG BIỂU")
    tbl_list_rows = [
        [num, title, str(page_map.get(f"{num}: {title}", "")) if page_map else ""]
        for num, title in model["tables_index"]
    ]
    add_docx_table(["Ký hiệu", "Tên bảng biểu", "Trang"], tbl_list_rows, [2.4, 11.8, 1.8])
    doc.add_page_break()

    # ---- DANH MỤC CÁC HÌNH VẼ ----
    front_heading("DANH MỤC CÁC HÌNH VẼ")
    fig_list_rows = [
        [num, title, str(page_map.get(f"{num}: {title}", "")) if page_map else ""]
        for num, title in model["figures_index"]
    ]
    add_docx_table(["Ký hiệu", "Tên hình vẽ", "Trang"], fig_list_rows, [2.4, 11.8, 1.8])

    # ---- MAIN BODY BLOCKS ----
    for b in model["blocks"]:
        k = b["kind"]
        if k == "pagebreak":
            doc.add_page_break()
        elif k == "h1":
            hd = doc.add_heading(b["text"], level=1)
            for r in hd.runs:
                _set_run_tnr(r, size_pt=15.0, bold=True, color_hex=NAVY)
        elif k == "h2":
            hd = doc.add_heading(b["text"], level=2)
            for r in hd.runs:
                _set_run_tnr(r, size_pt=13.5, bold=True, color_hex=NAVY)
        elif k == "h3":
            hd = doc.add_heading(b["text"], level=3)
            for r in hd.runs:
                _set_run_tnr(r, size_pt=13.0, bold=True, italic=False, color_hex=INK)
        elif k == "p":
            body_para(b["text"], indent=b.get("indent", True), align=b.get("align", "justify"))
        elif k == "bullets":
            for item in b["items"]:
                bp = doc.add_paragraph(style="List Bullet")
                bp.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                bp.paragraph_format.line_spacing = 1.25
                bp.paragraph_format.space_after = Pt(4)
                _add_rich_runs(bp, item, size_pt=13.0)
        elif k == "code":
            t = doc.add_table(rows=1, cols=1)
            t.alignment = WD_TABLE_ALIGNMENT.CENTER
            _set_table_borders(t, "CFD8DC")
            cell = t.cell(0, 0)
            cell.width = Cm(16.0)
            _set_cell_shading(cell, "F5F7FA")
            _set_cell_margins(cell, top=90, start=120, bottom=90, end=120)
            cp = cell.paragraphs[0]
            cp.paragraph_format.space_after = Pt(1)
            cp.paragraph_format.line_spacing = 1.15
            r = cp.add_run("\n".join(b["lines"]))
            r.font.name = "Consolas"
            r.font.size = Pt(9.5)
            r.font.color.rgb = RGBColor.from_string(NAVY.lstrip("#"))
            sp = doc.add_paragraph()
            sp.paragraph_format.space_after = Pt(4)
        elif k == "table":
            add_docx_table(b["headers"], b["rows"], b["widths"], caption=b["caption"])
        elif k == "figure":
            img_path = Path(b["path"])
            ip = doc.add_paragraph()
            ip.alignment = WD_ALIGN_PARAGRAPH.CENTER
            ip.paragraph_format.space_before = Pt(6)
            ip.paragraph_format.space_after = Pt(3)
            ip.paragraph_format.keep_with_next = True
            ip.add_run().add_picture(str(img_path), width=Cm(min(b["width_cm"], 15.6)))

            cap = doc.add_paragraph()
            cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
            cap.paragraph_format.space_after = Pt(2)
            cap.paragraph_format.keep_with_next = True
            _set_run_tnr(cap.add_run(b["caption"]), size_pt=11.5, bold=True, italic=True, color_hex=NAVY)

            src = doc.add_paragraph()
            src.alignment = WD_ALIGN_PARAGRAPH.CENTER
            src.paragraph_format.space_after = Pt(8)
            _add_rich_runs(src, b["source"], size_pt=9.5, base_color=MUTED)

    output = REPORTS / "bao_cao_do_an_big_data_nyc_taxi.docx"
    doc.save(output)
    return output


# ---------------------------------------------------------------------------
# 4. PDF BUILDER (Two-Pass Real TOC & Exact Page Numbers — Times New Roman)
# ---------------------------------------------------------------------------


def _register_tnr_fonts() -> None:
    pdfmetrics.registerFont(TTFont("TNR", str(FONT_DIR / "times.ttf")))
    pdfmetrics.registerFont(TTFont("TNR-Bold", str(FONT_DIR / "timesbd.ttf")))
    pdfmetrics.registerFont(TTFont("TNR-Italic", str(FONT_DIR / "timesi.ttf")))
    pdfmetrics.registerFont(TTFont("TNR-BoldItalic", str(FONT_DIR / "timesbi.ttf")))
    pdfmetrics.registerFont(TTFont("Consolas", str(FONT_DIR / "consola.ttf")))
    pdfmetrics.registerFontFamily(
        "TNR",
        normal="TNR",
        bold="TNR-Bold",
        italic="TNR-Italic",
        boldItalic="TNR-BoldItalic",
    )


def _rl_markup(text: str, in_table: bool = False, in_header: bool = False) -> str:
    s = escape(text)
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    code_sz = "8.2" if in_table else "9.3"
    code_col = "#FFFFFF" if in_header else "#162F4A"
    s = re.sub(r"`(.+?)`", rf'<font name="Consolas" size="{code_sz}" color="{code_col}">\1</font>', s)
    s = re.sub(r"\*(.+?)\*", r"<i>\1</i>", s)
    return s.replace("\n", "<br/>")


class AcademicReportDocTemplate(BaseDocTemplate):
    def __init__(self, filename: str, **kwargs):
        super().__init__(filename, **kwargs)
        self.page_map: dict[str, int] = {}

        frame_cover = Frame(2.0 * cm, 2.0 * cm, A4[0] - 4.0 * cm, A4[1] - 4.0 * cm, id="cover_frame")
        frame_body = Frame(3.0 * cm, 2.0 * cm, A4[0] - 5.0 * cm, A4[1] - 4.2 * cm, id="body_frame")
        self.addPageTemplates(
            [
                PageTemplate(id="Cover", frames=[frame_cover], onPage=self._draw_cover_page),
                PageTemplate(id="Body", frames=[frame_body], onPage=self._draw_body_page),
            ]
        )

    @staticmethod
    def _draw_cover_page(canvas_obj, _doc) -> None:
        canvas_obj.saveState()
        w, h = A4
        m_out = 1.45 * cm
        m_in = 1.65 * cm
        canvas_obj.setStrokeColor(colors.HexColor(NAVY))
        canvas_obj.setLineWidth(2.0)
        canvas_obj.rect(m_out, m_out, w - 2 * m_out, h - 2 * m_out)
        canvas_obj.setLineWidth(0.75)
        canvas_obj.rect(m_in, m_in, w - 2 * m_in, h - 2 * m_in)
        canvas_obj.restoreState()

    @staticmethod
    def _draw_body_page(canvas_obj, doc_obj) -> None:
        canvas_obj.saveState()
        w, h = A4
        # Subtle top header line
        canvas_obj.setStrokeColor(colors.HexColor("#D5DFE8"))
        canvas_obj.setLineWidth(0.5)
        canvas_obj.line(3.0 * cm, h - 1.55 * cm, w - 2.0 * cm, h - 1.55 * cm)
        canvas_obj.setFont("TNR-Italic", 8.8)
        canvas_obj.setFillColor(colors.HexColor(MUTED))
        canvas_obj.drawString(3.0 * cm, h - 1.38 * cm, "Báo cáo Đồ án Big Data – Samsung Innovation Campus (SIC)")
        canvas_obj.drawRightString(w - 2.0 * cm, h - 1.38 * cm, "NYC Yellow Taxi 2024 · Apache Spark")

        # Bottom footer line + page number (page_num - 1 so cover is unnumbered and page 2 = 1? Or exact PDF page index?)
        # Using Arabic page numbers starting from page 2 (i.e. doc_obj.page - 1) so cover has NO page number and first content page is 1!
        canvas_obj.line(3.0 * cm, 1.55 * cm, w - 2.0 * cm, 1.55 * cm)
        canvas_obj.setFont("TNR", 9.5)
        canvas_obj.setFillColor(colors.HexColor(INK))
        display_page = doc_obj.page - 1
        canvas_obj.drawCentredString(3.0 * cm + (w - 5.0 * cm) / 2.0, 1.05 * cm, str(display_page))
        canvas_obj.restoreState()

    def afterFlowable(self, flowable) -> None:
        if isinstance(flowable, Paragraph):
            style_name = flowable.style.name
            text = flowable.getPlainText()
            display_page = self.page - 1
            if style_name == "H1":
                self.page_map[text] = display_page
                self.notify("TOCEntry", (0, text, display_page))
            elif style_name == "H2":
                self.page_map[text] = display_page
                self.notify("TOCEntry", (1, text, display_page))
            elif style_name == "H3":
                self.page_map[text] = display_page
                self.notify("TOCEntry", (2, text, display_page))
            elif style_name in ("TableCaption", "FigCaption"):
                self.page_map[text] = display_page


def build_pdf(model: dict) -> tuple[Path, dict[str, int], int]:
    _register_tnr_fonts()
    output = REPORTS / "bao_cao_do_an_big_data_nyc_taxi.pdf"

    st = getSampleStyleSheet()
    st.add(ParagraphStyle(name="CovTop", fontName="TNR-Bold", fontSize=13.5, leading=18, alignment=TA_CENTER, textColor=colors.HexColor(NAVY)))
    st.add(ParagraphStyle(name="CovSub", fontName="TNR-Bold", fontSize=12.5, leading=17, alignment=TA_CENTER, textColor=colors.HexColor(BLUE)))
    st.add(ParagraphStyle(name="CovMain", fontName="TNR-Bold", fontSize=21, leading=27, alignment=TA_CENTER, textColor=colors.HexColor(NAVY)))
    st.add(ParagraphStyle(name="CovTitle", fontName="TNR-Bold", fontSize=16, leading=22, alignment=TA_CENTER, textColor=colors.HexColor(NAVY)))
    st.add(ParagraphStyle(name="CovEn", fontName="TNR-Italic", fontSize=11.5, leading=16, alignment=TA_CENTER, textColor=colors.HexColor(MUTED)))
    st.add(ParagraphStyle(name="CovMetaK", fontName="TNR-Bold", fontSize=12.5, leading=18, alignment=TA_LEFT, textColor=colors.HexColor(INK)))
    st.add(ParagraphStyle(name="CovMetaV", fontName="TNR", fontSize=12.5, leading=18, alignment=TA_LEFT, textColor=colors.HexColor(INK)))

    st.add(ParagraphStyle(name="FrontTitle", fontName="TNR-Bold", fontSize=15, leading=20, alignment=TA_CENTER, textColor=colors.HexColor(NAVY), spaceAfter=12, keepWithNext=True))
    st.add(ParagraphStyle(name="H1", fontName="TNR-Bold", fontSize=14.5, leading=19.5, alignment=TA_LEFT, textColor=colors.HexColor(NAVY), spaceBefore=4, spaceAfter=8, keepWithNext=True))
    st.add(ParagraphStyle(name="H2", fontName="TNR-Bold", fontSize=12.8, leading=17.5, alignment=TA_LEFT, textColor=colors.HexColor(NAVY), spaceBefore=9, spaceAfter=5, keepWithNext=True))
    st.add(ParagraphStyle(name="H3", fontName="TNR-Bold", fontSize=12.0, leading=16.5, alignment=TA_LEFT, textColor=colors.HexColor(INK), spaceBefore=7, spaceAfter=4, keepWithNext=True))
    st.add(ParagraphStyle(name="BodyIndent", fontName="TNR", fontSize=12.0, leading=16.5, alignment=TA_JUSTIFY, firstLineIndent=0.8 * cm, textColor=colors.HexColor(INK), spaceAfter=6))
    st.add(ParagraphStyle(name="BodyFlat", fontName="TNR", fontSize=12.0, leading=16.5, alignment=TA_JUSTIFY, textColor=colors.HexColor(INK), spaceAfter=5))
    st.add(ParagraphStyle(name="BulletItem", fontName="TNR", fontSize=11.8, leading=16.0, alignment=TA_JUSTIFY, leftIndent=16, firstLineIndent=-10, textColor=colors.HexColor(INK), spaceAfter=4))
    st.add(ParagraphStyle(name="TableCaption", fontName="TNR-BoldItalic", fontSize=11.0, leading=14.5, alignment=TA_CENTER, textColor=colors.HexColor(NAVY), spaceBefore=6, spaceAfter=4, keepWithNext=True))
    st.add(ParagraphStyle(name="FigCaption", fontName="TNR-BoldItalic", fontSize=10.8, leading=14.0, alignment=TA_CENTER, textColor=colors.HexColor(NAVY), spaceBefore=4, spaceAfter=2, keepWithNext=True))
    st.add(ParagraphStyle(name="FigSource", fontName="TNR-Italic", fontSize=9.3, leading=12.0, alignment=TA_CENTER, textColor=colors.HexColor(MUTED), spaceAfter=8))
    st.add(ParagraphStyle(name="TH", fontName="TNR-Bold", fontSize=10.0, leading=12.8, alignment=TA_CENTER, textColor=colors.white))
    st.add(ParagraphStyle(name="TD", fontName="TNR", fontSize=9.8, leading=12.8, alignment=TA_LEFT, textColor=colors.HexColor(INK)))
    st.add(ParagraphStyle(name="CodeStyle", fontName="Consolas", fontSize=8.5, leading=12.0, alignment=TA_LEFT, textColor=colors.HexColor(NAVY)))

    toc = TableOfContents()
    toc.dotsMinLevel = 0
    toc.levelStyles = [
        ParagraphStyle(name="TOC1", fontName="TNR-Bold", fontSize=11.0, leading=14.0, leftIndent=0, firstLineIndent=0, spaceBefore=2.0, textColor=colors.HexColor(NAVY)),
        ParagraphStyle(name="TOC2", fontName="TNR", fontSize=10.5, leading=13.2, leftIndent=16, firstLineIndent=0, spaceBefore=0.5, textColor=colors.HexColor(INK)),
        ParagraphStyle(name="TOC3", fontName="TNR-Italic", fontSize=10.0, leading=12.4, leftIndent=32, firstLineIndent=0, spaceBefore=0.2, textColor=colors.HexColor(MUTED)),
    ]

    total_w = A4[0] - 5.0 * cm  # 16.0 cm

    def make_pdf_table(headers: list[str], rows: list[list[str]], widths_cm: list[float], caption: str | None = None) -> list:
        items = []
        if caption:
            items.append(Paragraph(escape(caption), st["TableCaption"]))
        col_sum = sum(widths_cm)
        col_widths = [(w / col_sum) * total_w for w in widths_cm]
        data = [[Paragraph(_rl_markup(h, in_table=True, in_header=True), st["TH"]) for h in headers]]
        for row in rows:
            data.append([Paragraph(_rl_markup(str(c), in_table=True), st["TD"]) for c in row])
        t = PdfTable(data, colWidths=col_widths, repeatRows=1)
        ts = [
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(NAVY)),
            ("GRID", (0, 0), (-1, -1), 0.45, colors.HexColor(BORDER_HEX)),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ]
        for idx in range(1, len(data)):
            if idx % 2 == 0:
                ts.append(("BACKGROUND", (0, idx), (-1, idx), colors.HexColor(LIGHT_BG)))
        t.setStyle(TableStyle(ts))
        items.append(t)
        items.append(Spacer(1, 0.25 * cm))
        return items

    def build_story(page_map_pass1: dict[str, int] | None = None) -> list:
        story: list = []
        # ---- COVER PAGE ----
        story.append(Spacer(1, 0.5 * cm))
        story.append(Paragraph("BỘ GIÁO DỤC VÀ ĐÀO TẠO", st["CovTop"]))
        story.append(Paragraph("CHƯƠNG TRÌNH SAMSUNG INNOVATION CAMPUS (SIC)", st["CovTop"]))
        story.append(Paragraph("KHÓA HỌC BIG DATA", st["CovSub"]))
        story.append(Spacer(1, 0.25 * cm))
        story.append(Paragraph("----------------***----------------", st["CovEn"]))
        story.append(Spacer(1, 2.0 * cm))
        story.append(Paragraph("BÁO CÁO ĐỒ ÁN CUỐI KHÓA", st["CovMain"]))
        story.append(Spacer(1, 0.9 * cm))
        story.append(Paragraph("ĐỀ TÀI:", st["CovTop"]))
        story.append(Spacer(1, 0.35 * cm))
        story.append(Paragraph("PHÂN TÍCH NHU CẦU VÀ CHẤT LƯỢNG DỮ LIỆU<br/>NYC YELLOW TAXI NĂM 2024 BẰNG APACHE SPARK", st["CovTitle"]))
        story.append(Spacer(1, 0.35 * cm))
        story.append(Paragraph("(Analyzing NYC Yellow Taxi 2024 Demand and Data Quality with Apache Spark)", st["CovEn"]))
        story.append(Spacer(1, 2.5 * cm))

        meta_data = [
            [Paragraph("Môn học:", st["CovMetaK"]), Paragraph("Big Data – Samsung Innovation Campus", st["CovMetaV"])],
            [Paragraph("Sinh viên thực hiện:", st["CovMetaK"]), Paragraph("Phạm Minh Phúc", st["CovMetaV"])],
            [Paragraph("Lớp:", st["CovMetaK"]), Paragraph("ACT_01", st["CovMetaV"])],
            [Paragraph("Phạm vi dữ liệu:", st["CovMetaK"]), Paragraph("NYC TLC Yellow Taxi (01/2024 – 12/2024)", st["CovMetaV"])],
        ]
        mt = PdfTable(meta_data, colWidths=[5.4 * cm, 8.8 * cm])
        mt.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5)]))
        story.append(mt)
        story.append(Spacer(1, 5.1 * cm))
        story.append(Paragraph("Hà Nội, năm 2026", st["CovTop"]))

        story.append(NextPageTemplate("Body"))
        story.append(PageBreak())

        # ---- LỜI CẢM ƠN ----
        story.append(Paragraph("LỜI CẢM ƠN", st["FrontTitle"]))
        for txt in (
            "Trong suốt quá trình học tập, nghiên cứu và hoàn thiện đồ án cuối khóa học phần Big Data, em đã nhận được sự quan tâm, hướng dẫn tận tình và hỗ trợ quý báu từ thầy cô, chương trình đào tạo cùng gia đình và bạn bè.",
            "Trước hết, em xin gửi lời cảm ơn chân thành đến chương trình **Samsung Innovation Campus (SIC)** đã mang đến một môi trường học tập chuyên nghiệp, bài bản và gắn liền với bài toán kỹ thuật dữ liệu thực tế, giúp em tiếp cận có hệ thống với Apache Spark, kiến trúc dữ liệu phân tầng và kỹ năng kiểm chứng thực nghiệm.",
            "Em xin bày tỏ lòng biết ơn sâu sắc tới Quý thầy/cô giảng viên hướng dẫn đã trực tiếp truyền đạt kiến thức nền tảng, định hướng phạm vi đề tài và đóng góp nhiều nhận xét kỹ thuật quan trọng giúp hệ thống và báo cáo được hoàn thiện chặt chẽ.",
            "Do thời gian và tài nguyên phần cứng còn giới hạn trong môi trường máy trạm cục bộ, báo cáo không tránh khỏi những thiếu sót nhất định. Em rất mong tiếp tục nhận được sự góp ý của Quý thầy/cô để hoàn thiện hơn trong các dự án tương lai.",
        ):
            story.append(Paragraph(_rl_markup(txt), st["BodyIndent"]))
        story.append(Spacer(1, 0.5 * cm))
        story.append(Paragraph("<i>Em xin chân thành cảm ơn!</i>", ParagraphStyle(name="SigR", parent=st["BodyFlat"], alignment=TA_RIGHT)))
        story.append(PageBreak())

        # ---- TÓM TẮT ----
        story.append(Paragraph("TÓM TẮT", st["FrontTitle"]))
        for txt in (
            "Đồ án xây dựng và kiểm chứng một đường ống xử lý dữ liệu theo lô (batch pipeline) hoàn chỉnh cho tập dữ liệu **NYC Yellow Taxi năm 2024** do Ủy ban Taxi và Xe Limousine thành phố New York (TLC) công bố, gồm 12 tệp Parquet tháng (**41.169.720 bản ghi**, 693,00 MB, 19 cột) và bảng tra cứu 265 khu vực taxi. Hệ thống được đóng gói bằng Docker Compose với hai container tách biệt tài nguyên (`spark` 4 CPU/8 GiB và `dashboard` 1 CPU/2 GiB), vận hành theo kiến trúc 4 tầng **Raw → Silver → Gold → Serving** sử dụng Apache Spark/PySpark 4.3.0 (`local[4]`), Apache Parquet, DuckDB và Streamlit.",
            "Tại tầng Silver, toàn bộ **41.169.720 bản ghi nguồn** được đối soát chính xác thành **41.155.786 bản ghi hợp lệ (accepted, 99,966%)** và **13.934 bản ghi cách ly (quarantine, 0,034%)** kèm đầy đủ mã lỗi (96,96% do thời lượng không dương); năm trường tùy chọn được bảo toàn giá trị NULL (9,937% trên accepted) và các trường hợp ngoại lai được gắn 5 nhóm cờ bất thường mà không bị xóa im lặng. Tầng Gold tổng hợp thành 4 tập dữ liệu Parquet (2.527.586 dòng, 104,45 MB) đã qua xác thực đọc lại độc lập 12/12 tháng. Phân tích dữ liệu thực tế cho thấy đỉnh nhu cầu rơi vào tháng 10 (3,83 triệu chuyến), khung giờ 18:00–18:59 (2,95 triệu chuyến), Thứ Năm (6,43 triệu chuyến); Manhattan chiếm 88,42% lượt đón và JFK Airport dẫn đầu với 1,99 triệu lượt.",
            "Thực nghiệm hiệu năng trên Spark `local[4]` (3 lần lặp) ghi nhận thời gian trung vị tăng từ **18,229 giây** (1 tháng) lên **118,400 giây** (12 tháng). Trên cùng phép chiếu 17 cột tháng 01/2024, định dạng Parquet nhỏ hơn CSV **9,40 lần** (37,95 MB so với 356,78 MB), đọc nhanh hơn **2,18 lần** (3,207 s so với 6,989 s) và giảm 21,25% tổng thời gian workload với 3/3 cặp kết quả khớp tuyệt đối. Báo cáo cũng trình bày trung thực các giới hạn về môi trường đơn máy, bộ đệm hệ điều hành, độ phủ tiền tip tiền mặt và phạm vi dữ liệu TLC.",
        ):
            story.append(Paragraph(_rl_markup(txt), st["BodyIndent"]))
        story.append(Spacer(1, 0.2 * cm))
        story.append(
            Paragraph(
                _rl_markup("**Từ khóa:** Dữ liệu lớn (Big Data); Apache Spark; PySpark; Apache Parquet; Kiến trúc Medallion; Chất lượng dữ liệu; NYC Yellow Taxi; DuckDB; Streamlit."),
                st["BodyFlat"],
            )
        )
        story.append(PageBreak())

        # ---- MỤC LỤC (ReportLab auto TOC) ----
        story.append(Paragraph("MỤC LỤC", st["FrontTitle"]))
        story.append(toc)
        story.append(PageBreak())

        # ---- DANH MỤC TỪ VIẾT TẮT ----
        story.append(Paragraph("DANH MỤC CÁC TỪ VIẾT TẮT", st["FrontTitle"]))
        story.extend(make_pdf_table(["Từ viết tắt", "Thuật ngữ tiếng Anh", "Giải thích tiếng Việt"], model["abbreviations"], [2.6, 5.4, 8.0]))
        story.append(PageBreak())

        # ---- DANH MỤC CÁC BẢNG BIỂU ----
        story.append(Paragraph("DANH MỤC CÁC BẢNG BIỂU", st["FrontTitle"]))
        tbl_rows = [
            [num, title, str(page_map_pass1.get(f"{num}: {title}", "–")) if page_map_pass1 else "–"]
            for num, title in model["tables_index"]
        ]
        story.extend(make_pdf_table(["Ký hiệu", "Tên bảng biểu", "Trang"], tbl_rows, [2.4, 11.8, 1.8]))
        story.append(PageBreak())

        # ---- DANH MỤC CÁC HÌNH VẼ ----
        story.append(Paragraph("DANH MỤC CÁC HÌNH VẼ", st["FrontTitle"]))
        fig_rows = [
            [num, title, str(page_map_pass1.get(f"{num}: {title}", "–")) if page_map_pass1 else "–"]
            for num, title in model["figures_index"]
        ]
        story.extend(make_pdf_table(["Ký hiệu", "Tên hình vẽ", "Trang"], fig_rows, [2.4, 11.8, 1.8]))

        # ---- MAIN BODY ----
        for b in model["blocks"]:
            k = b["kind"]
            if k == "pagebreak":
                story.append(PageBreak())
            elif k == "h1":
                story.append(Paragraph(escape(b["text"]), st["H1"]))
            elif k == "h2":
                story.append(Paragraph(escape(b["text"]), st["H2"]))
            elif k == "h3":
                story.append(Paragraph(escape(b["text"]), st["H3"]))
            elif k == "p":
                sty = st["BodyIndent"] if b.get("indent", True) else st["BodyFlat"]
                story.append(Paragraph(_rl_markup(b["text"]), sty))
            elif k == "bullets":
                for item in b["items"]:
                    story.append(Paragraph("• " + _rl_markup(item), st["BulletItem"]))
            elif k == "code":
                code_html = "<br/>".join(escape(line) for line in b["lines"])
                ct = PdfTable([[Paragraph(code_html, st["CodeStyle"])]], colWidths=[total_w])
                ct.setStyle(
                    TableStyle(
                        [
                            ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(LIGHT_BG)),
                            ("BOX", (0, 0), (-1, -1), 0.6, colors.HexColor(BORDER_HEX)),
                            ("LEFTPADDING", (0, 0), (-1, -1), 8),
                            ("RIGHTPADDING", (0, 0), (-1, -1), 8),
                            ("TOPPADDING", (0, 0), (-1, -1), 6),
                            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                        ]
                    )
                )
                story.append(ct)
                story.append(Spacer(1, 0.2 * cm))
            elif k == "table":
                story.extend(make_pdf_table(b["headers"], b["rows"], b["widths"], caption=b["caption"]))
            elif k == "figure":
                img_path = Path(b["path"])
                with Image.open(img_path) as im:
                    iw, ih = im.size
                w_pt = min(b["width_cm"] * cm, total_w)
                h_pt = w_pt * (ih / iw)
                if h_pt > 10.2 * cm:
                    h_pt = 10.2 * cm
                    w_pt = h_pt * (iw / ih)
                img_el = PdfImage(str(img_path), width=w_pt, height=h_pt)
                if b.get("framed"):
                    frame_tbl = PdfTable([[img_el]], colWidths=[w_pt + 4])
                    frame_tbl.setStyle(
                        TableStyle(
                            [
                                ("BOX", (0, 0), (-1, -1), 0.75, colors.HexColor("#90A4AE")),
                                ("LEFTPADDING", (0, 0), (-1, -1), 2),
                                ("RIGHTPADDING", (0, 0), (-1, -1), 2),
                                ("TOPPADDING", (0, 0), (-1, -1), 2),
                                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                            ]
                        )
                    )
                    visual = frame_tbl
                else:
                    visual = img_el
                story.append(
                    KeepTogether(
                        [
                            Spacer(1, 0.15 * cm),
                            visual,
                            Paragraph(escape(b["caption"]), st["FigCaption"]),
                            Paragraph(_rl_markup(b["source"]), st["FigSource"]),
                        ]
                    )
                )
        return story

    # Pass 1: discover exact table/figure page numbers via multiBuild
    doc1 = AcademicReportDocTemplate(
        str(output),
        pagesize=A4,
        title="Báo cáo Đồ án Big Data — Phân tích nhu cầu và chất lượng dữ liệu NYC Yellow Taxi 2024",
        author="Samsung Innovation Campus (SIC)",
    )
    doc1.multiBuild(build_story(None))
    discovered_map = dict(doc1.page_map)

    # Pass 2: rebuild with exact table & figure page numbers populated in Danh mục bảng biểu / hình vẽ
    toc2 = TableOfContents()
    toc2.dotsMinLevel = 0
    toc2.levelStyles = toc.levelStyles
    toc = toc2
    doc2 = AcademicReportDocTemplate(
        str(output),
        pagesize=A4,
        title="Báo cáo Đồ án Big Data — Phân tích nhu cầu và chất lượng dữ liệu NYC Yellow Taxi 2024",
        author="Samsung Innovation Campus (SIC)",
    )
    doc2.multiBuild(build_story(discovered_map))
    return output, dict(doc2.page_map), doc2.page


def main() -> None:
    figs = make_all_figures()
    model = build_report_model(figs)
    pdf_path, page_map, pdf_pages = build_pdf(model)
    docx_path = build_docx(model, page_map=page_map)

    summary = {
        "docx_path": str(docx_path),
        "docx_bytes": docx_path.stat().st_size,
        "pdf_path": str(pdf_path),
        "pdf_bytes": pdf_path.stat().st_size,
        "pdf_pages": pdf_pages,
        "figures_count": len(model["figures_index"]),
        "tables_count": len(model["tables_index"]),
        "page_map": page_map,
    }
    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
