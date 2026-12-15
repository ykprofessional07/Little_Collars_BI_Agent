"""
================================================================================
FILE: app.py
PURPOSE: Little Collars (Sita Apparel Pvt. Ltd.) — Automated Analytics & AI RCA Agent
         - Sleek Gemini-style left sidebar (RCA + MIS 2x3 Grid + Upload + ⚙️)
         - Floating Bottom-Right Clickable 3D "Ask Me Anything" AI Avatar
         - Zero-overlap Chart Cards (Title in header bar + bottom horizontal legend)
         - Clean Calendar Date Picker & Segment Slicers
================================================================================
"""

import os
import glob
import base64
from datetime import datetime
import streamlit as st
from src.data_loader import load_files_into_duckdb
from src.sql_queries import (
    get_available_segments,
    get_daily_report,
    get_monthly_report,
    get_yoy_report,
    get_mom_report,
    get_stock_report,
    get_returns_qc_report,
)
from src.charts import (
    render_gauge_chart,
    get_ranked_chart_options,
    render_dynamic_chart,
)
from src.ai_engine import run_ai_rca, run_general_chat


# ==============================================================================
# BLOCK 1: PAGE CONFIG & SESSION STATE
# ==============================================================================
st.set_page_config(
    page_title="Little Collars BI | Analytics & AI RCA",
    page_icon="👔",
    layout="wide",
    initial_sidebar_state="expanded",
)

defaults = {
    "db_con": None,
    "tables": {},
    "active_nav": "MIS",          # "MIS", "RCA"
    "active_report": "Daily",     # "Daily", "Monthly", "Yearly", "MoM", "Stock", "ReturnsQC"
    "rca_result": None,
    "chat_history": [],
    "theme_mode": "Light Executive",
    "show_tech_details": False,
}
for k, v in defaults.items():
    if k not in st.session_state:
        st.session_state[k] = v


# ==============================================================================
# BLOCK 2: DETECT BRAND LOGO & ai_assistant FROM assets/
# ==============================================================================
def _load_asset_images():
    brand_logo = None
    for pattern in ("images*", "logo*"):
        matches = glob.glob(os.path.join("assets", pattern))
        if matches:
            brand_logo = matches[0]
            break

    avatar_matches = glob.glob(os.path.join("assets", "ai_assistant*"))
    avatar_logo = avatar_matches[0] if avatar_matches else None
    return brand_logo, avatar_logo


def _img_to_base64(path: str) -> str:
    with open(path, "rb") as f:
        return base64.b64encode(f.read()).decode("utf-8")


brand_logo_path, avatar_logo_path = _load_asset_images()
avatar_b64 = _img_to_base64(avatar_logo_path) if avatar_logo_path else ""


# ==============================================================================
# BLOCK 3: SLEEK EXECUTIVE CSS + FLOATING BOTTOM-RIGHT 3D AVATAR POPOVER
# ==============================================================================
is_dark = st.session_state.theme_mode == "Dark BI Mode"

if is_dark:
    app_bg = "#0F172A"
    sidebar_bg = "#111827"
    card_bg = "#1E293B"
    border_col = "#334155"
    text_primary = "#F8FAFC"
    text_muted = "#94A3B8"
    accent_color = "#3B82F6"
else:
    app_bg = "#F4F7FB"
    sidebar_bg = "#FFFFFF"
    card_bg = "#FFFFFF"
    border_col = "#E2E8F0"
    text_primary = "#0F172A"
    text_muted = "#64748B"
    accent_color = "#2563EB"

avatar_bg_css = (
    f"background-image: url('data:image/png;base64,{avatar_b64}') !important;"
    "background-size: contain !important;"
    "background-repeat: no-repeat !important;"
    "background-position: center !important;"
    if avatar_b64
    else "background: linear-gradient(135deg, #2563EB, #7C3AED) !important;"
)

st.markdown(
    f"""
    <style>
        .stApp {{
            background-color: {app_bg};
            color: {text_primary};
        }}
        .main .block-container {{
            padding-top: 3.3rem !important;
            padding-bottom: 5.5rem !important;
            padding-left: 1.8rem !important;
            padding-right: 1.8rem !important;
        }}
        section[data-testid="stSidebar"] {{
            background-color: {sidebar_bg};
            border-right: 1px solid {border_col};
            width: 295px !important;
        }}
        section[data-testid="stSidebar"] .block-container {{
            padding-top: 0.85rem !important;
            padding-bottom: 1rem !important;
            padding-left: 0.85rem !important;
            padding-right: 0.85rem !important;
        }}
        section[data-testid="stSidebar"] hr {{
            margin-top: 0.5rem !important;
            margin-bottom: 0.5rem !important;
        }}
        section[data-testid="stSidebar"] .stButton > button {{
            padding: 0.35rem 0.5rem !important;
            font-size: 13px !important;
            border-radius: 8px !important;
            min-height: 36px !important;
        }}
        .kpi-card {{
            background: {card_bg};
            border: 1px solid {border_col};
            border-top: 4px solid {accent_color};
            border-radius: 12px;
            padding: 13px 15px;
            box-shadow: 0 2px 8px rgba(15, 23, 42, 0.05);
            margin-bottom: 10px;
        }}
        .kpi-title {{
            font-size: 11.5px;
            font-weight: 600;
            color: {text_muted};
            text-transform: uppercase;
            letter-spacing: 0.4px;
            margin-bottom: 3px;
        }}
        .kpi-value {{
            font-size: 23px;
            font-weight: 800;
            color: {text_primary};
            line-height: 1.2;
        }}
        .kpi-sub {{
            font-size: 11px;
            font-weight: 600;
            color: #10B981;
            margin-top: 3px;
        }}
        .chart-card-title {{
            font-size: 14.5px;
            font-weight: 800;
            color: {text_primary};
            padding-top: 4px;
            line-height: 1.3;
        }}
        .dash-banner {{
            background: linear-gradient(90deg, #1E3A8A 0%, #2563EB 100%);
            color: #FFFFFF;
            padding: 12px 18px;
            border-radius: 10px;
            font-size: 17px;
            font-weight: 700;
            letter-spacing: 0.2px;
            margin-bottom: 14px;
            box-shadow: 0 3px 10px rgba(37, 99, 235, 0.16);
        }}
        .welcome-box {{
            background: {card_bg};
            border: 1px solid {border_col};
            border-left: 6px solid #2563EB;
            border-radius: 14px;
            padding: 28px 30px;
            margin-top: 8px;
            box-shadow: 0 6px 20px rgba(15, 23, 42, 0.06);
        }}
        .welcome-title {{
            font-size: 24px;
            font-weight: 800;
            color: {text_primary};
            margin-bottom: 6px;
        }}
        .welcome-sub {{
            font-size: 15px;
            color: {text_muted};
            margin-bottom: 16px;
            line-height: 1.5;
        }}
        .mis-box-label {{
            font-size: 11px;
            font-weight: 700;
            color: {text_muted};
            text-transform: uppercase;
            letter-spacing: 0.6px;
            margin-top: 2px;
            margin-bottom: 4px;
        }}
        /* Floating Bottom-Right Clickable 3D Avatar Button */
        .st-key-floating_ai_assistant {{
            position: fixed !important;
            bottom: 20px !important;
            right: 24px !important;
            z-index: 99999 !important;
            width: 86px !important;
            height: 86px !important;
        }}
        .st-key-floating_ai_assistant button {{
            width: 86px !important;
            height: 86px !important;
            border-radius: 16px !important;
            background-color: transparent !important;
            {avatar_bg_css}
            border: none !important;
            box-shadow: none !important;
            padding: 0 !important;
            overflow: visible !important;
            transition: transform 0.2s ease !important;
        }}
        .st-key-floating_ai_assistant button:hover {{
            transform: scale(1.08) !important;
        }}
        .st-key-floating_ai_assistant button > div,
        .st-key-floating_ai_assistant button p,
        .st-key-floating_ai_assistant button svg {{
            opacity: 0 !important;
            visibility: hidden !important;
        }}
    </style>
    """,
    unsafe_allow_html=True,
)

def render_kpi_card(title: str, value: str, subtitle: str = "", top_color: str = "#2563EB"):
    st.markdown(
        f"""
        <div class="kpi-card" style="border-top-color: {top_color};">
            <div class="kpi-title">{title}</div>
            <div class="kpi-value">{value}</div>
            <div class="kpi-sub">{subtitle}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_smart_chart_card(
    chart_id: str,
    df,
    x_col: str,
    y_col: str,
    title: str,
    is_time_series: bool = False,
    secondary_y: str | None = None,
    color_col: str | None = None,
):
    """Card header mein Title + right par ✨ Switch button rakhta hai (0% overlap)."""
    if df is None or df.empty:
        return
    options = get_ranked_chart_options(df, x_col, y_col, is_time_series=is_time_series)
    with st.container(border=True):
        c_title, c_opt = st.columns([3.8, 1.3])
        with c_title:
            st.markdown(f'<div class="chart-card-title">{title}</div>', unsafe_allow_html=True)
        with c_opt:
            with st.popover("✨ Switch", use_container_width=True):
                chosen_type = st.radio(
                    "AI-Ranked Charts:",
                    options=options,
                    index=0,
                    key=f"chart_mode_{chart_id}",
                )
        fig = render_dynamic_chart(
            df=df,
            chart_type=chosen_type,
            x_col=x_col,
            y_col=y_col,
            secondary_y=secondary_y,
            color_col=color_col,
            dark_mode=is_dark,
        )
        st.plotly_chart(fig, use_container_width=True)


@st.dialog("📋 Table Data Preview", width="large")
def show_table_modal(table_name: str):
    if table_name in st.session_state.tables:
        df = st.session_state.tables[table_name]
        st.caption(f"Table: **{table_name}** | Rows: **{len(df)}** | Columns: **{len(df.columns)}**")
        st.dataframe(df, use_container_width=True, height=420, hide_index=True)


# ==============================================================================
# BLOCK 4: SLEEK GEMINI-STYLE LEFT SIDEBAR
# ==============================================================================
try:
    api_key = st.secrets.get("NVIDIA_API_KEY", "")
except Exception:
    api_key = ""

with st.sidebar:
    head_c1, head_c2 = st.columns([1, 2.6])
    with head_c1:
        if brand_logo_path:
            st.image(brand_logo_path, use_container_width=True)
        else:
            st.markdown("## 👔")
    with head_c2:
        st.markdown("<div style='font-size:18px;font-weight:800;line-height:1.15;margin-top:2px;'>Little Collars BI</div>", unsafe_allow_html=True)
        st.markdown(f"<div style='font-size:11.5px;color:{text_muted};margin-top:2px;'>Automated Analytics & AI RCA Agent</div>", unsafe_allow_html=True)

    st.divider()

    st.markdown('<div class="mis-box-label">📊 MIS Reporting Dashboards</div>', unsafe_allow_html=True)
    with st.container(border=True):
        r1c1, r1c2 = st.columns(2)
        if r1c1.button("📅 Daily", use_container_width=True, type="primary" if st.session_state.active_nav == "MIS" and st.session_state.active_report == "Daily" else "secondary"):
            st.session_state.active_nav = "MIS"
            st.session_state.active_report = "Daily"
            st.rerun()
        if r1c2.button("🗓️ Monthly", use_container_width=True, type="primary" if st.session_state.active_nav == "MIS" and st.session_state.active_report == "Monthly" else "secondary"):
            st.session_state.active_nav = "MIS"
            st.session_state.active_report = "Monthly"
            st.rerun()

        r2c1, r2c2 = st.columns(2)
        if r2c1.button("📊 Yearly", use_container_width=True, type="primary" if st.session_state.active_nav == "MIS" and st.session_state.active_report == "Yearly" else "secondary"):
            st.session_state.active_nav = "MIS"
            st.session_state.active_report = "Yearly"
            st.rerun()
        if r2c2.button("📈 MoM", use_container_width=True, type="primary" if st.session_state.active_nav == "MIS" and st.session_state.active_report == "MoM" else "secondary"):
            st.session_state.active_nav = "MIS"
            st.session_state.active_report = "MoM"
            st.rerun()

        r3c1, r3c2 = st.columns(2)
        if r3c1.button("📦 Stock", use_container_width=True, type="primary" if st.session_state.active_nav == "MIS" and st.session_state.active_report == "Stock" else "secondary"):
            st.session_state.active_nav = "MIS"
            st.session_state.active_report = "Stock"
            st.rerun()
        if r3c2.button("↩️ Returns", use_container_width=True, type="primary" if st.session_state.active_nav == "MIS" and st.session_state.active_report == "ReturnsQC" else "secondary"):
            st.session_state.active_nav = "MIS"
            st.session_state.active_report = "ReturnsQC"
            st.rerun()

    if st.button(
        "🔍  AI Root Cause Analysis (RCA)",
        use_container_width=True,
        type="primary" if st.session_state.active_nav == "RCA" else "secondary",
    ):
        st.session_state.active_nav = "RCA"
        st.rerun()

    st.divider()

    st.markdown('<div class="mis-box-label">📂 Upload Data Files</div>', unsafe_allow_html=True)
    uploaded_files = st.file_uploader(
        "Upload Excel/CSV files",
        type=["xlsx", "xls", "csv"],
        accept_multiple_files=True,
        label_visibility="collapsed",
    )
    if st.button("⚡ Process Uploads", use_container_width=True, type="primary"):
        if uploaded_files:
            with st.spinner("Loading tables..."):
                con, tables = load_files_into_duckdb(uploaded_files)
                st.session_state.db_con = con
                st.session_state.tables = tables
                st.session_state.rca_result = None
            st.success(f"{len(tables)} tables ready!")
        else:
            st.warning("Pehle Excel/CSV file select karein.")

    if st.session_state.tables:
        st.markdown('<div class="mis-box-label">✅ Active Tables</div>', unsafe_allow_html=True)
        for t_name, df in st.session_state.tables.items():
            tc1, tc2 = st.columns([2.5, 1])
            tc1.markdown(f"<div style='font-size:12.5px;padding-top:6px;'><b>{t_name}</b> ({len(df)})</div>", unsafe_allow_html=True)
            if tc2.button("View", key=f"view_tbl_{t_name}", use_container_width=True):
                show_table_modal(t_name)

    st.divider()

    set_c1, _ = st.columns([1, 3])
    with set_c1:
        with st.popover("⚙️"):
            st.markdown("**App & Developer Settings**")
            st.session_state.theme_mode = st.radio(
                "🎨 Dashboard Theme:",
                ["Light Executive", "Dark BI Mode"],
                index=0 if st.session_state.theme_mode == "Light Executive" else 1,
            )
            st.session_state.show_tech_details = st.checkbox(
                "🛠️ Show SQL Queries & Raw Tables",
                value=st.session_state.show_tech_details,
            )
            st.divider()
            if st.button("🧪 Load Developer Test Data", use_container_width=True):
                sample_path = os.path.join("data", "little_collars_master.xlsx")
                if os.path.exists(sample_path):
                    con, tables = load_files_into_duckdb([sample_path])
                    st.session_state.db_con = con
                    st.session_state.tables = tables
                    st.session_state.rca_result = None
                    st.rerun()
                else:
                    st.error("`data/little_collars_master.xlsx` not found.")


# ==============================================================================
# BLOCK 5: MAIN CLEAN WORKSPACE
# ==============================================================================
nav = st.session_state.active_nav
con = st.session_state.db_con
tables = st.session_state.tables

if nav == "MIS":
    if not tables:
        st.markdown('<div class="dash-banner">Little Collars — Executive MIS & Operations Intelligence</div>', unsafe_allow_html=True)
        st.markdown(
            """
            <div class="welcome-box">
                <div class="welcome-title">👋 Little Collars greets you — Welcome to your AI Analytics & RCA Agent!</div>
                <div class="welcome-sub">
                    Sita Apparel Pvt. Ltd. ke daily sales, marketplace payouts, inventory alerts, aur factory QC ko ek hi click mein analyze karein.
                </div>
                <div style="font-size:14px;line-height:1.8;">
                    <b>🚀 Shuru karne ke 3 aasaan steps:</b><br>
                    1️⃣ Left sidebar mein <b>📂 Upload Data Files</b> se apni Excel/CSV sheets upload karke <b>⚡ Process Uploads</b> dabayein.<br>
                    2️⃣ <b>📊 MIS Reporting Dashboards</b> se koi bhi report (<i>Daily, Monthly, Yearly, MoM, Stock, Returns</i>) chunein.<br>
                    3️⃣ Deep diagnosis ke liye <b>🔍 AI Root Cause Analysis (RCA)</b> ya bottom-right ke <b>Ask Me Anything</b> avatar par click karein.
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
    else:
        rep = st.session_state.active_report

        # === REPORT A: DAILY REPORT ===
        if rep == "Daily":
            st.markdown('<div class="dash-banner">📅 Daily Sales & Fulfillment Command Center</div>', unsafe_allow_html=True)
            init_d = get_daily_report(con, tables)
            if not init_d or "available_dates" not in init_d:
                st.warning("Is report ke liye `Orders_Fact` table upload karna zaroori hai.")
            else:
                clean_date_strs = [str(d)[:10] for d in init_d["available_dates"]]
                parsed_dates = [datetime.strptime(d, "%Y-%m-%d").date() for d in clean_date_strs]
                min_dt, max_dt = min(parsed_dates), max(parsed_dates)

                seg_options = get_available_segments(tables, "Orders_Fact")
                with st.container(border=True):
                    s1, s2, s3 = st.columns([1.2, 1.2, 1.4])
                    picked_dt = s1.date_input(
                        "🗓️ Slicer 1: Select Date",
                        value=max_dt,
                        min_value=min_dt,
                        max_value=max_dt,
                    )
                    chosen_date_str = picked_dt.strftime("%Y-%m-%d")

                    seg_label = s2.selectbox(
                        "🎯 Slicer 2: Segment By",
                        ["None"] + list(seg_options.keys()),
                        index=1 if seg_options else 0,
                    )
                    seg_col, seg_val = None, "All"
                    if seg_label != "None" and seg_label in seg_options:
                        seg_col, vals = seg_options[seg_label]
                        seg_val = s3.selectbox(f"Filter {seg_label}", ["All"] + vals, index=0)
                    else:
                        s3.selectbox("Filter Value", ["All"], disabled=True)

                matched_raw = next((raw for raw in init_d["available_dates"] if str(raw).startswith(chosen_date_str)), None)
                if not matched_raw:
                    st.info(f"📅 **{chosen_date_str}** ke liye koi orders nahi mile. Available dates: `{min_dt}` se `{max_dt}` ke beech koi date chunein.")
                else:
                    data = get_daily_report(con, tables, selected_date=matched_raw, seg_col=seg_col, seg_val=seg_val)
                    kpi = data["kpis"].iloc[0]

                    k1, k2, k3, k4, k5 = st.columns(5)
                    with k1:
                        render_kpi_card("Orders", f"{int(kpi['total_orders'])}", f"Date: {chosen_date_str}", "#2563EB")
                    with k2:
                        render_kpi_card("Units Sold", f"{int(kpi['units_sold'])}", "Total Pcs", "#7C3AED")
                    with k3:
                        render_kpi_card("Net Revenue", f"₹{kpi['net_revenue']:,.0f}", "After Discount", "#10B981")
                    with k4:
                        render_kpi_card("Gross Margin", f"₹{kpi['gross_margin']:,.0f}", f"Margin: {kpi['margin_pct'] or 0}%", "#F59E0B")
                    with k5:
                        render_kpi_card("Pending Dispatch", f"{int(kpi['pending_dispatch'])}", "Action Queue", "#F43F5E")

                    g1, g2, g3 = st.columns([1.1, 1.3, 1.3])
                    with g1:
                        with st.container(border=True):
                            st.markdown('<div class="chart-card-title">Delivered Order %</div>', unsafe_allow_html=True)
                            st.plotly_chart(
                                render_gauge_chart(
                                    float(kpi["delivered_pct"] or 0),
                                    target=85.0,
                                    dark_mode=is_dark,
                                ),
                                use_container_width=True,
                            )
                    with g2:
                        render_smart_chart_card("daily_ch", data["by_channel"], "sales_channel", "net_revenue", "Net Revenue by Channel (₹)")
                    with g3:
                        render_smart_chart_card("daily_cat", data["by_category"], "category", "net_revenue", "Category Sales Split (₹)")

                    if st.session_state.show_tech_details or not data["pending_orders"].empty:
                        with st.container(border=True):
                            st.markdown(f"**🚚 Pending / In-Transit Orders ({chosen_date_str})**")
                            if data["pending_orders"].empty:
                                st.success("Is selection ke saare orders deliver ho chuke hain!")
                            else:
                                st.dataframe(data["pending_orders"], use_container_width=True, hide_index=True)

        # === REPORT B: MONTHLY REPORT ===
        elif rep == "Monthly":
            st.markdown('<div class="dash-banner">🗓️ Monthly Sales, Margin & Channel Performance</div>', unsafe_allow_html=True)
            init_m = get_monthly_report(con, tables)
            if not init_m or "available_months" not in init_m:
                st.warning("Is report ke liye `Orders_Fact` table upload karna zaroori hai.")
            else:
                seg_options = get_available_segments(tables, "Orders_Fact")
                with st.container(border=True):
                    s1, s2, s3 = st.columns([1.2, 1.2, 1.4])
                    chosen_month = s1.selectbox("📆 Slicer 1: Select Month", init_m["available_months"], index=0)
                    seg_label = s2.selectbox("🎯 Slicer 2: Segment By", ["None"] + list(seg_options.keys()), index=1 if seg_options else 0)
                    seg_col, seg_val = None, "All"
                    if seg_label != "None" and seg_label in seg_options:
                        seg_col, vals = seg_options[seg_label]
                        seg_val = s3.selectbox(f"Filter {seg_label}", ["All"] + vals, index=0)
                    else:
                        s3.selectbox("Filter Value", ["All"], disabled=True)

                data = get_monthly_report(con, tables, selected_month=chosen_month, seg_col=seg_col, seg_val=seg_val)
                kpi = data["kpis"].iloc[0]

                k1, k2, k3, k4, k5 = st.columns(5)
                with k1:
                    render_kpi_card("Net Revenue", f"₹{kpi['net_revenue']:,.0f}", f"Period: {chosen_month}", "#2563EB")
                with k2:
                    render_kpi_card("Gross Margin", f"₹{kpi['gross_margin']:,.0f}", "Net Profit Contribution", "#10B981")
                with k3:
                    render_kpi_card("Gross Margin %", f"{kpi['margin_pct'] or 0}%", "Target: 40%", "#F59E0B")
                with k4:
                    render_kpi_card("Total Orders", f"{int(kpi['total_orders'])}", f"{int(kpi['units_sold'])} Units", "#7C3AED")
                with k5:
                    render_kpi_card("Avg Order Value", f"₹{kpi['aov'] or 0:,.0f}", "Per Order", "#06B6D4")

                r1c1, r1c2 = st.columns([1.4, 1])
                with r1c1:
                    render_smart_chart_card("m_trend", data["daily_pulse"], "order_date", "net_revenue", "Day-by-Day Revenue Trend (₹)", is_time_series=True)
                with r1c2:
                    render_smart_chart_card("m_ch", data["by_channel"], "sales_channel", "net_revenue", "Channel Revenue Contribution (₹)")

                r2c1, r2c2, r2c3 = st.columns([1.2, 1.2, 0.9])
                with r2c1:
                    render_smart_chart_card("m_cat", data["by_category"], "category", "net_revenue", "Revenue by Apparel Category (₹)")
                with r2c2:
                    render_smart_chart_card("m_age", data["by_age"], "age_size", "units_sold", "Demand by Kids Age Size (Units)")
                with r2c3:
                    with st.container(border=True):
                        st.markdown('<div class="chart-card-title">Margin % vs Target</div>', unsafe_allow_html=True)
                        st.plotly_chart(
                            render_gauge_chart(float(kpi["margin_pct"] or 0), target=40.0, dark_mode=is_dark),
                            use_container_width=True,
                        )

        # === REPORT C: YEARLY REPORT ===
        elif rep == "Yearly":
            st.markdown('<div class="dash-banner">📊 Year-on-Year (YoY) & Quarterly Growth Dashboard</div>', unsafe_allow_html=True)
            data = get_yoy_report(con, tables)
            if not data or data["yearly_summary"].empty:
                st.warning("Yearly report ke liye `Orders_Fact` table upload karein.")
            else:
                ys = data["yearly_summary"]
                latest = ys.iloc[-1]
                k1, k2, k3, k4 = st.columns(4)
                with k1:
                    render_kpi_card("Latest Year Revenue", f"₹{latest['net_revenue']:,.0f}", f"Year {int(latest['year'])}", "#2563EB")
                with k2:
                    render_kpi_card("Latest Year Margin", f"₹{latest['gross_margin']:,.0f}", f"Margin: {latest['margin_pct']}%", "#10B981")
                with k3:
                    yoy_g = latest["yoy_rev_growth_pct"]
                    render_kpi_card("YoY Revenue Growth", f"{yoy_g}%" if yoy_g == yoy_g else "Base Year", "vs Prior Year", "#F59E0B")
                with k4:
                    render_kpi_card("Annual Units Sold", f"{int(latest['units_sold']):,}", f"{int(latest['orders'])} Orders", "#7C3AED")

                c1, c2 = st.columns([1.4, 1])
                with c1:
                    render_smart_chart_card("yoy_q", data["quarter_channel"], "quarter", "net_revenue", "Quarterly Revenue by Channel (₹)", color_col="sales_channel")
                with c2:
                    render_smart_chart_card("yoy_city", data["top_cities"], "destination_city", "net_revenue", "Top 10 Revenue Cities (₹)")

                if st.session_state.show_tech_details:
                    with st.container(border=True):
                        st.dataframe(ys, use_container_width=True, hide_index=True)

        # === REPORT D: MONTH-ON-MONTH CHANGE ===
        elif rep == "MoM":
            st.markdown('<div class="dash-banner">📈 Month-on-Month (MoM) Growth & Margin Variance</div>', unsafe_allow_html=True)
            data = get_mom_report(con, tables)
            if not data or data["mom_trend"].empty:
                st.warning("MoM report ke liye `Orders_Fact` table upload karein.")
            else:
                df_m = data["mom_trend"]
                last_m = df_m.iloc[-1]
                k1, k2, k3, k4 = st.columns(4)
                with k1:
                    render_kpi_card("Latest Month", str(last_m["month"]), f"{int(last_m['total_orders'])} Orders", "#2563EB")
                with k2:
                    render_kpi_card("Month Net Revenue", f"₹{last_m['net_revenue']:,.0f}", f"MoM Δ: ₹{last_m['mom_rev_diff'] or 0:,.0f}", "#10B981")
                with k3:
                    g_val = last_m["mom_growth_pct"]
                    render_kpi_card("MoM Growth %", f"{g_val}%" if g_val == g_val else "Base Month", "vs Previous Month", "#F59E0B")
                with k4:
                    render_kpi_card("Month Margin %", f"{last_m['margin_pct']}%", f"₹{last_m['gross_margin']:,.0f} Margin", "#7C3AED")

                c1, c2 = st.columns([1.4, 1])
                with c1:
                    render_smart_chart_card("mom_combo", df_m, "month", "net_revenue", "MoM Net Revenue vs Gross Margin (₹)", is_time_series=True, secondary_y="gross_margin")
                with c2:
                    render_smart_chart_card("mom_mpct", df_m, "month", "margin_pct", "Monthly Gross Margin % Trajectory", is_time_series=True)

                if st.session_state.show_tech_details:
                    with st.container(border=True):
                        st.dataframe(df_m, use_container_width=True, hide_index=True)

        # === REPORT E: STOCK & INVENTORY ===
        elif rep == "Stock":
            st.markdown('<div class="dash-banner">📦 Inventory Health, Trending SKUs & Reorder Alerts</div>', unsafe_allow_html=True)
            data = get_stock_report(con, tables)
            c1, c2 = st.columns([1.2, 1])
            with c1:
                if "trending_skus" in data:
                    render_smart_chart_card("stk_top", data["trending_skus"], "product_name", "units_sold", "🔥 Top 10 Trending Products (Units Sold)")
            with c2:
                if "stock_status" in data:
                    render_smart_chart_card("stk_stat", data["stock_status"], "stock_status", "total_units", "Inventory Stock Health Breakdown")

            if "low_stock" in data and not data["low_stock"].empty:
                with st.container(border=True):
                    st.markdown("**🚨 Immediate Reorder Alerts (`Closing Stock <= Reorder Level`)**")
                    st.dataframe(data["low_stock"], use_container_width=True, hide_index=True)

        # === REPORT F: RETURNS & QC OPS ===
        elif rep == "ReturnsQC":
            st.markdown('<div class="dash-banner">↩️ Marketplace Returns, RTO Leakage & Factory QC</div>', unsafe_allow_html=True)
            data = get_returns_qc_report(con, tables)
            c1, c2 = st.columns(2)
            with c1:
                if "returns_by_channel" in data:
                    render_smart_chart_card("ret_ch", data["returns_by_channel"], "sales_channel", "net_payout", "Net Payout After Returns by Channel (₹)")
            with c2:
                if "qc_lines" in data:
                    render_smart_chart_card("qc_ln", data["qc_lines"], "tailoring_line", "defect_pct", "Tailoring Line Defect Rate %")

            c3, c4 = st.columns(2)
            with c3:
                if "return_reasons" in data:
                    render_smart_chart_card("ret_rsn", data["return_reasons"], "reason", "claim_count", "Top Return & RTO Reasons")
            with c4:
                if "qc_skus" in data and not data["qc_skus"].empty:
                    with st.container(border=True):
                        st.markdown("**🧵 High-Defect SKUs (>5% Rejection)**")
                        st.dataframe(data["qc_skus"], use_container_width=True, hide_index=True)


# ------------------------------------------------------------------------------
# VIEW 2: AI ROOT CAUSE ANALYSIS (RCA)
# ------------------------------------------------------------------------------
elif nav == "RCA":
    st.markdown('<div class="dash-banner">🔍 AI Root Cause Analysis (Data-Backed Diagnostics)</div>', unsafe_allow_html=True)
    st.caption("Apni current business problem likhein. AI uploaded Excel data par SQL run karke Root Cause, Financial Impact aur Solutions dega.")

    ex1, ex2, ex3 = st.columns(3)
    if ex1.button("📉 Negative margin / heavy discount SKUs", use_container_width=True):
        st.session_state["rca_input"] = "Kis SKU, category aur sales channel par discount ki wajah se negative gross margin ya loss ho raha hai?"
    if ex2.button("📦 Channel & COD RTO net payout loss", use_container_width=True):
        st.session_state["rca_input"] = "Returns_Ledger mein kis sales channel aur payment mode (COD vs Prepaid) par RTO aur Customer Return ki wajah se net payout negative ho raha hai?"
    if ex3.button("🧵 Tailoring line >5% QC defect rate", use_container_width=True):
        st.session_state["rca_input"] = "Production_QC mein kis tailoring line aur SKU ka defect rate 5% se zyada hai aur kitne pieces reject hue hain?"

    problem_text = st.text_area(
        "Describe your business problem:",
        key="rca_input",
        height=95,
        placeholder="Example: Myntra par net payout kam kyun aa raha hai aur kaunse SKUs loss mein ja rahe hain?",
    )

    if st.button("🚀 Run AI Root Cause Analysis", type="primary"):
        if not problem_text.strip():
            st.warning("Pehle apni problem statement likhein.")
        else:
            with st.spinner("AI is diagnosing your Excel data..."):
                st.session_state.rca_result = run_ai_rca(
                    api_key=api_key,
                    problem_statement=problem_text,
                    con=con,
                    tables=tables,
                )

    if st.session_state.rca_result:
        res = st.session_state.rca_result
        if "error" in res:
            st.error(res["error"])
        else:
            with st.container(border=True):
                st.markdown(res["analysis"])
            if st.session_state.show_tech_details:
                with st.expander("🛠️ Technical SQL & Raw Data Evidence", expanded=True):
                    st.code(res["sql"], language="sql")
                    st.dataframe(res["data"], use_container_width=True, hide_index=True)


# ==============================================================================
# BLOCK 6: FLOATING BOTTOM-RIGHT CLICKABLE 3D "ASK ME ANYTHING" AVATAR
# ==============================================================================
with st.container(key="floating_ai_assistant"):
    with st.popover("AI"):
        h1, h2 = st.columns([3, 1])
        h1.markdown("#### 🤖 Little Collars AI Assistant")
        if h2.button("Clear", key="clear_float_chat", use_container_width=True):
            st.session_state.chat_history = []
            st.rerun()
        st.caption("Ask about Excel, SQL, marketplace strategy, or business emails.")

        chat_box = st.container(height=310)
        with chat_box:
            if not st.session_state.chat_history:
                st.info("👋 Hi! Main Little Collars AI Assistant hoon. Koi bhi sawaal poochein!")
            for msg in st.session_state.chat_history:
                with st.chat_message(msg["role"]):
                    st.markdown(msg["content"])

        with st.form("floating_ai_form", clear_on_submit=True):
            f_col1, f_col2 = st.columns([4, 1.2])
            prompt_in = f_col1.text_input("Message", placeholder="Type your question...", label_visibility="collapsed")
            send_clicked = f_col2.form_submit_button("Send", use_container_width=True, type="primary")

        if send_clicked and prompt_in.strip():
            st.session_state.chat_history.append({"role": "user", "content": prompt_in.strip()})
            with st.spinner("Thinking..."):
                bot_reply = run_general_chat(api_key, st.session_state.chat_history)
            st.session_state.chat_history.append({"role": "assistant", "content": bot_reply})
            st.rerun()