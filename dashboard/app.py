"""Streamlit dashboard for verified NYC Yellow Taxi Gold aggregates."""

from __future__ import annotations

import os
from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st

from data import (
    DashboardQueryError,
    GoldDataError,
    load_boroughs,
    load_quality_summary,
    load_time_demand,
    load_zone_demand,
    validate_gold_data,
)


PROJECT_ROOT = Path(__file__).resolve().parents[1]
GOLD_ROOT = Path(os.environ.get("NYC_TAXI_GOLD_ROOT", PROJECT_ROOT / "data" / "gold"))
MONTH_LABELS = {
    month: f"{month:02d} - {name}"
    for month, name in enumerate(
        (
            "Tháng 1",
            "Tháng 2",
            "Tháng 3",
            "Tháng 4",
            "Tháng 5",
            "Tháng 6",
            "Tháng 7",
            "Tháng 8",
            "Tháng 9",
            "Tháng 10",
            "Tháng 11",
            "Tháng 12",
        ),
        start=1,
    )
}
WEEKDAY_LABELS = {
    1: "Chủ nhật",
    2: "Thứ hai",
    3: "Thứ ba",
    4: "Thứ tư",
    5: "Thứ năm",
    6: "Thứ sáu",
    7: "Thứ bảy",
}


@st.cache_data(ttl=300, show_spinner=False)
def _validate_gold(root: str) -> dict[str, dict[str, str]]:
    return validate_gold_data(Path(root))


@st.cache_data(ttl=300, show_spinner=False)
def _time_demand(root: str, months: tuple[int, ...], start: date, end: date) -> pd.DataFrame:
    return load_time_demand(Path(root), months, (start, end))


@st.cache_data(ttl=300, show_spinner=False)
def _zone_demand(
    root: str,
    dataset: str,
    months: tuple[int, ...],
    start: date,
    end: date,
    borough: str | None,
) -> pd.DataFrame:
    return load_zone_demand(Path(root), dataset, months, (start, end), borough)


@st.cache_data(ttl=300, show_spinner=False)
def _boroughs(root: str, dataset: str, months: tuple[int, ...]) -> tuple[str, ...]:
    return load_boroughs(Path(root), dataset, months)


@st.cache_data(ttl=300, show_spinner=False)
def _quality(root: str, months: tuple[int, ...]) -> pd.DataFrame:
    return load_quality_summary(Path(root), months)


def _show_data_error(error: GoldDataError) -> None:
    st.error(str(error))
    st.info("Kiểm tra `data/gold/` và chạy lại bước xác thực Gold của Phase 3 nếu cần.")


def _format_count(value: int) -> str:
    return f"{value:,}".replace(",", " ")


def _selection_caption(months: tuple[int, ...], date_range: tuple[date, date]) -> str:
    if len(months) == 12:
        month_text = "01–12/2024"
    else:
        month_text = ", ".join(f"{month:02d}/2024" for month in months)
    return f"Phạm vi tháng: {month_text} · ngày pickup: {date_range[0]:%d/%m/%Y}–{date_range[1]:%d/%m/%Y}"


def _quality_table(frame: pd.DataFrame) -> pd.DataFrame:
    displayed = frame[["quality_code", "record_count", "denominator_count", "record_rate"]].copy()
    displayed = displayed.rename(
        columns={
            "quality_code": "Mã chất lượng",
            "record_count": "Số bản ghi",
            "denominator_count": "Mẫu số",
            "record_rate": "Tỷ lệ (%)",
        }
    )
    displayed["Tỷ lệ (%)"] = displayed["Tỷ lệ (%)"].map(
        lambda value: None if pd.isna(value) else round(float(value) * 100, 4)
    )
    return displayed


st.set_page_config(
    page_title="NYC Yellow Taxi | Dashboard",
    page_icon="🚕",
    layout="wide",
)

st.title("Nhu cầu và chất lượng dữ liệu NYC Yellow Taxi")
st.caption("Năm 2024 · dữ liệu tổng hợp Gold Parquet · chỉ hiển thị aggregate, không đọc chuyến đi thô")

try:
    schemas = _validate_gold(str(GOLD_ROOT))
except GoldDataError as exc:
    _show_data_error(exc)
    st.stop()

with st.sidebar:
    st.header("Bộ lọc")
    selected_months = st.multiselect(
        "Tháng nguồn (2024)",
        options=list(MONTH_LABELS),
        default=list(MONTH_LABELS),
        format_func=lambda month: MONTH_LABELS[month],
    )
    selected_months_tuple = tuple(sorted(selected_months))
    selected_dates = st.date_input(
        "Ngày pickup",
        value=(date(2024, 1, 1), date(2024, 12, 31)),
        min_value=date(2024, 1, 1),
        max_value=date(2024, 12, 31),
    )

if not selected_months_tuple:
    st.info("Chưa chọn tháng. Hãy chọn ít nhất một tháng ở bộ lọc để xem dữ liệu.")
    st.stop()

if isinstance(selected_dates, tuple) and len(selected_dates) == 2:
    selected_date_range = (selected_dates[0], selected_dates[1])
elif isinstance(selected_dates, date):
    selected_date_range = (selected_dates, selected_dates)
else:
    st.info("Chọn ngày bắt đầu và ngày kết thúc để hiển thị dữ liệu.")
    st.stop()

st.caption(_selection_caption(selected_months_tuple, selected_date_range))

if len(schemas) == 4:
    st.caption("Đã kiểm tra schema của 4 Gold datasets trước khi truy vấn.")

overview_tab, zone_tab, quality_tab = st.tabs(
    ["Tổng quan nhu cầu", "Phân tích khu vực", "Chất lượng dữ liệu"]
)

with overview_tab:
    try:
        time_data = _time_demand(
            str(GOLD_ROOT), selected_months_tuple, *selected_date_range
        )
    except GoldDataError as exc:
        _show_data_error(exc)
        st.stop()
    except DashboardQueryError as exc:
        st.warning(str(exc))
        st.stop()

    if time_data.empty:
        st.info("Không có dữ liệu nhu cầu cho tháng và khoảng ngày đã chọn.")
    else:
        total_trips = int(time_data["trip_count"].sum())
        active_days = int(time_data["pickup_date"].nunique())
        peak_hour = int(
            time_data.groupby("pickup_hour", as_index=False)["trip_count"]
            .sum()
            .sort_values(["trip_count", "pickup_hour"], ascending=[False, True])
            .iloc[0]["pickup_hour"]
        )
        kpi_trip, kpi_days, kpi_peak = st.columns(3)
        kpi_trip.metric("Tổng chuyến accepted", _format_count(total_trips))
        kpi_days.metric("Số ngày có chuyến", _format_count(active_days))
        kpi_peak.metric("Giờ pickup cao điểm", f"{peak_hour:02d}:00–{peak_hour:02d}:59")

        daily = (
            time_data.groupby("pickup_date", as_index=False)["trip_count"]
            .sum()
            .sort_values("pickup_date")
            .set_index("pickup_date")
        )
        hourly = (
            time_data.groupby("pickup_hour", as_index=False)["trip_count"]
            .sum()
            .sort_values("pickup_hour")
            .set_index("pickup_hour")
        )
        weekdays = (
            time_data.groupby("pickup_weekday", as_index=False)["trip_count"]
            .sum()
            .sort_values("pickup_weekday")
        )
        weekdays["Ngày trong tuần"] = weekdays["pickup_weekday"].map(WEEKDAY_LABELS)
        weekdays = weekdays.set_index("Ngày trong tuần")[["trip_count"]]

        left, right = st.columns((2, 1))
        with left:
            st.subheader("Chuyến accepted theo ngày pickup")
            st.line_chart(daily, x_label="Ngày pickup", y_label="Số chuyến")
        with right:
            st.subheader("Theo giờ pickup")
            st.bar_chart(hourly, x_label="Giờ pickup (0–23)", y_label="Số chuyến")
        st.subheader("Theo thứ trong tuần")
        st.bar_chart(weekdays, x_label="Ngày trong tuần", y_label="Số chuyến")
        st.caption(
            "Tổng chuyến lấy từ `demand_by_time` duy nhất; các bảng Gold khác không được cộng chồng."
        )

with zone_tab:
    st.write(
        "Bảng xếp hạng cộng `trip_count` theo zone trên các bucket thời gian đang lọc. "
        "Bảng drop-off vẫn được nhóm theo **thời điểm pickup** trong hợp đồng Gold, không phải giờ trả khách."
    )
    zone_type = st.radio(
        "Loại khu vực",
        options=("Điểm đón", "Điểm trả"),
        horizontal=True,
    )
    dataset = (
        "demand_by_pickup_zone" if zone_type == "Điểm đón" else "demand_by_dropoff_zone"
    )
    borough_column = "pickup_borough" if zone_type == "Điểm đón" else "dropoff_borough"
    try:
        boroughs = _boroughs(str(GOLD_ROOT), dataset, selected_months_tuple)
    except GoldDataError as exc:
        _show_data_error(exc)
        st.stop()
    except DashboardQueryError as exc:
        st.warning(str(exc))
        st.stop()

    borough_options = ("Tất cả khu vực", *boroughs)
    selected_borough = st.selectbox("Quận/khu vực", borough_options)
    borough_filter = None if selected_borough == "Tất cả khu vực" else selected_borough
    try:
        zone_data = _zone_demand(
            str(GOLD_ROOT),
            dataset,
            selected_months_tuple,
            *selected_date_range,
            borough_filter,
        )
    except GoldDataError as exc:
        _show_data_error(exc)
        st.stop()
    except DashboardQueryError as exc:
        st.warning(str(exc))
        st.stop()

    if zone_data.empty:
        st.info("Không có zone phù hợp với bộ lọc tháng, ngày và quận/khu vực.")
    else:
        zone_name_column = (
            "pickup_zone_name" if zone_type == "Điểm đón" else "dropoff_zone_name"
        )
        chart_data = zone_data.set_index(zone_name_column)[["trip_count"]].sort_values(
            "trip_count"
        )
        st.subheader(f"Top {len(zone_data)} zone — {zone_type.lower()}")
        st.bar_chart(chart_data, x_label="Số chuyến", y_label="Zone")
        display_data = zone_data.rename(
            columns={
                zone_name_column: "Tên zone",
                borough_column: "Quận/khu vực",
                "trip_count": "Số chuyến",
            }
        )
        st.dataframe(
            display_data[["Tên zone", "Quận/khu vực", "Số chuyến"]],
            hide_index=True,
            width="stretch",
        )

with quality_tab:
    st.info(
        "Quality summary có grain theo tháng, không theo ngày. Bộ lọc ngày không áp dụng tại đây; "
        "bộ lọc tháng vẫn được áp dụng."
    )
    try:
        quality_data = _quality(str(GOLD_ROOT), selected_months_tuple)
    except GoldDataError as exc:
        _show_data_error(exc)
        st.stop()
    except DashboardQueryError as exc:
        st.warning(str(exc))
        st.stop()

    if quality_data.empty:
        st.info("Gold quality summary không có dữ liệu cho tháng đã chọn.")
    else:
        totals = quality_data[
            quality_data["quality_category"].isin(
                ["accepted_records", "rejected_records"]
            )
        ].set_index("quality_category")
        accepted_count = (
            int(totals.loc["accepted_records", "record_count"])
            if "accepted_records" in totals.index
            else None
        )
        rejected_count = (
            int(totals.loc["rejected_records", "record_count"])
            if "rejected_records" in totals.index
            else None
        )
        accepted_col, rejected_col = st.columns(2)
        if accepted_count is None:
            accepted_col.metric("Accepted", "Chưa có dữ liệu")
        else:
            accepted_col.metric("Accepted", _format_count(accepted_count))
        if rejected_count is None:
            rejected_col.metric("Rejected / quarantine", "Chưa có dữ liệu")
        else:
            rejected_rate = float(
                totals.loc["rejected_records", "record_rate"]
            ) * 100
            rejected_col.metric(
                "Rejected / quarantine",
                _format_count(rejected_count),
                f"{rejected_rate:.3f}% trong tổng bản ghi theo tháng",
            )

        st.warning(
            "Reason codes và anomaly flags có thể chồng lấp; không cộng các mã này để suy ra "
            "tổng số bản ghi. NULL được giữ nguyên theo quality summary, không impute."
        )
        category_sections = (
            ("rejection_reason", "Lý do quarantine"),
            ("accepted_anomaly_flag", "Anomaly flags trên accepted"),
            ("accepted_null_values", "NULL trên accepted"),
            ("rejected_null_values", "NULL trên rejected"),
        )
        for category, title in category_sections:
            subset = quality_data[quality_data["quality_category"] == category]
            st.subheader(title)
            if subset.empty:
                st.info(f"Không có dòng `{category}` được ghi trong Gold cho bộ lọc hiện tại.")
                continue
            st.dataframe(
                _quality_table(subset),
                hide_index=True,
                width="stretch",
                column_config={
                    "Số bản ghi": st.column_config.NumberColumn(format="%d"),
                    "Mẫu số": st.column_config.NumberColumn(format="%d"),
                    "Tỷ lệ (%)": st.column_config.NumberColumn(format="%.4f%%"),
                },
            )

with st.expander("Schema Gold đã xác minh"):
    for dataset_name, schema in schemas.items():
        st.caption(dataset_name)
        st.code(", ".join(f"{name}: {kind}" for name, kind in schema.items()))
