"""
================================================================================
FILE: src/sql_queries.py
PURPOSE: Little Collars (Sita Apparel Pvt. Ltd.) ke 6 MIS Dashboards ke liye
         DuckDB SQL Queries + Dynamic Slicers (Date, Month, Segment).
================================================================================
"""

import duckdb
import pandas as pd


def run_safe_query(con: duckdb.DuckDBPyConnection, query: str) -> pd.DataFrame:
    try:
        return con.execute(query).df()
    except Exception:
        return pd.DataFrame()


# ==============================================================================
# HELPER: AVAILABLE SEGMENTS & FILTER BUILDER
# Kaam: Uploaded Orders_Fact ke columns ke hisaab se available business segments
#       (Sales Channel, Category, Age Size, Dispatch Status) aur unki values dena.
# ==============================================================================
SEGMENT_LABELS = {
    "sales_channel": "Sales Channel",
    "category": "Product Category",
    "age_size": "Kids Age Size",
    "dispatch_status": "Dispatch Status",
}


def get_available_segments(tables: dict, table_name: str = "Orders_Fact") -> dict:
    if table_name not in tables:
        return {}
    df = tables[table_name]
    seg_map = {}
    for col, label in SEGMENT_LABELS.items():
        if col in df.columns:
            vals = sorted([str(v) for v in df[col].dropna().unique().tolist() if str(v).strip()])
            if vals:
                seg_map[label] = (col, vals)
    return seg_map


def _build_where(conditions: list[str]) -> str:
    clean = [c for c in conditions if c]
    return ("WHERE " + " AND ".join(clean)) if clean else ""


# ==============================================================================
# REPORT 1: DAILY REPORT (2 Slicers: Specific Date + Segment)
# ==============================================================================
def get_daily_report(
    con: duckdb.DuckDBPyConnection,
    tables: dict,
    selected_date: str | None = None,
    seg_col: str | None = None,
    seg_val: str | None = None,
) -> dict:
    results = {}
    if "Orders_Fact" not in tables:
        return results

    dates_df = run_safe_query(
        con,
        "SELECT DISTINCT CAST(order_date AS DATE) AS dt FROM Orders_Fact WHERE order_date IS NOT NULL ORDER BY dt DESC",
    )
    if dates_df.empty:
        return results

    avail_dates = [str(d) for d in dates_df["dt"].tolist()]
    results["available_dates"] = avail_dates
    target_date = selected_date if selected_date in avail_dates else avail_dates[0]
    results["selected_date"] = target_date

    conds = [f"CAST(order_date AS DATE) = DATE '{target_date}'"]
    if seg_col and seg_val and seg_val != "All":
        safe_val = seg_val.replace("'", "''")
        conds.append(f"CAST({seg_col} AS VARCHAR) = '{safe_val}'")
    where_sql = _build_where(conds)

    results["kpis"] = run_safe_query(
        con,
        f"""
        SELECT
            '{target_date}' AS report_date,
            COUNT(DISTINCT order_id) AS total_orders,
            COALESCE(SUM(order_qty), 0) AS units_sold,
            ROUND(COALESCE(SUM(net_revenue), 0), 2) AS net_revenue,
            ROUND(COALESCE(SUM(gross_margin), 0), 2) AS gross_margin,
            ROUND(COALESCE(SUM(gross_margin), 0) * 100.0 / NULLIF(SUM(net_revenue), 0), 1) AS margin_pct,
            ROUND(SUM(CASE WHEN dispatch_status = 'Delivered' THEN 1 ELSE 0 END) * 100.0 / NULLIF(COUNT(*), 0), 1) AS delivered_pct,
            SUM(CASE WHEN dispatch_status != 'Delivered' THEN 1 ELSE 0 END) AS pending_dispatch
        FROM Orders_Fact
        {where_sql}
        """,
    )

    results["by_channel"] = run_safe_query(
        con,
        f"""
        SELECT sales_channel, COUNT(DISTINCT order_id) AS orders,
               ROUND(SUM(net_revenue), 2) AS net_revenue,
               ROUND(SUM(gross_margin), 2) AS gross_margin
        FROM Orders_Fact {where_sql}
        GROUP BY 1 ORDER BY net_revenue DESC
        """,
    )

    results["by_category"] = run_safe_query(
        con,
        f"""
        SELECT category, SUM(order_qty) AS units_sold,
               ROUND(SUM(net_revenue), 2) AS net_revenue,
               ROUND(SUM(gross_margin), 2) AS gross_margin
        FROM Orders_Fact {where_sql}
        GROUP BY 1 ORDER BY net_revenue DESC
        """,
    )

    results["by_status"] = run_safe_query(
        con,
        f"""
        SELECT dispatch_status, COUNT(DISTINCT order_id) AS orders,
               ROUND(SUM(net_revenue), 2) AS net_revenue
        FROM Orders_Fact {where_sql}
        GROUP BY 1 ORDER BY orders DESC
        """,
    )

    results["pending_orders"] = run_safe_query(
        con,
        f"""
        SELECT order_id, sales_channel, sku_code, product_name, age_size,
               order_qty, ROUND(net_revenue, 0) AS net_revenue, dispatch_status, courier_partner, destination_city
        FROM Orders_Fact
        {where_sql} AND dispatch_status != 'Delivered'
        ORDER BY order_id DESC
        """,
    )
    return results


# ==============================================================================
# REPORT 2: MONTHLY REPORT (2 Slicers: Month + Segment)
# ==============================================================================
def get_monthly_report(
    con: duckdb.DuckDBPyConnection,
    tables: dict,
    selected_month: str = "All",
    seg_col: str | None = None,
    seg_val: str | None = None,
) -> dict:
    results = {}
    if "Orders_Fact" not in tables:
        return results

    months_df = run_safe_query(
        con,
        "SELECT DISTINCT STRFTIME(CAST(order_date AS DATE), '%Y-%m') AS ym FROM Orders_Fact WHERE order_date IS NOT NULL ORDER BY ym DESC",
    )
    if months_df.empty:
        return results

    results["available_months"] = ["All"] + months_df["ym"].tolist()

    conds = ["order_date IS NOT NULL"]
    if selected_month and selected_month != "All":
        conds.append(f"STRFTIME(CAST(order_date AS DATE), '%Y-%m') = '{selected_month}'")
    if seg_col and seg_val and seg_val != "All":
        safe_val = seg_val.replace("'", "''")
        conds.append(f"CAST({seg_col} AS VARCHAR) = '{safe_val}'")
    where_sql = _build_where(conds)

    results["kpis"] = run_safe_query(
        con,
        f"""
        SELECT
            COUNT(DISTINCT order_id) AS total_orders,
            COALESCE(SUM(order_qty), 0) AS units_sold,
            ROUND(COALESCE(SUM(net_revenue), 0), 2) AS net_revenue,
            ROUND(COALESCE(SUM(gross_margin), 0), 2) AS gross_margin,
            ROUND(COALESCE(SUM(gross_margin), 0) * 100.0 / NULLIF(SUM(net_revenue), 0), 1) AS margin_pct,
            ROUND(COALESCE(SUM(net_revenue), 0) / NULLIF(COUNT(DISTINCT order_id), 0), 0) AS aov
        FROM Orders_Fact
        {where_sql}
        """,
    )

    results["daily_pulse"] = run_safe_query(
        con,
        f"""
        SELECT CAST(order_date AS DATE) AS order_date,
               ROUND(SUM(net_revenue), 2) AS net_revenue,
               ROUND(SUM(gross_margin), 2) AS gross_margin,
               SUM(order_qty) AS units_sold
        FROM Orders_Fact {where_sql}
        GROUP BY 1 ORDER BY 1
        """,
    )

    results["by_channel"] = run_safe_query(
        con,
        f"""
        SELECT sales_channel,
               COUNT(DISTINCT order_id) AS orders,
               ROUND(SUM(net_revenue), 2) AS net_revenue,
               ROUND(SUM(gross_margin), 2) AS gross_margin
        FROM Orders_Fact {where_sql}
        GROUP BY 1 ORDER BY net_revenue DESC
        """,
    )

    results["by_category"] = run_safe_query(
        con,
        f"""
        SELECT category,
               SUM(order_qty) AS units_sold,
               ROUND(SUM(net_revenue), 2) AS net_revenue,
               ROUND(SUM(gross_margin), 2) AS gross_margin
        FROM Orders_Fact {where_sql}
        GROUP BY 1 ORDER BY net_revenue DESC
        """,
    )

    results["by_age"] = run_safe_query(
        con,
        f"""
        SELECT age_size, SUM(order_qty) AS units_sold, ROUND(SUM(net_revenue), 2) AS net_revenue
        FROM Orders_Fact {where_sql}
        GROUP BY 1 ORDER BY units_sold DESC
        """,
    )
    return results


# ==============================================================================
# REPORT 3: YEARLY REPORT (YoY & Quarterly Performance)
# ==============================================================================
def get_yoy_report(con: duckdb.DuckDBPyConnection, tables: dict) -> dict:
    results = {}
    if "Orders_Fact" not in tables:
        return results

    results["yearly_summary"] = run_safe_query(
        con,
        """
        WITH yr AS (
            SELECT
                EXTRACT(YEAR FROM CAST(order_date AS DATE))::INT AS year,
                COUNT(DISTINCT order_id) AS orders,
                SUM(order_qty) AS units_sold,
                ROUND(SUM(net_revenue), 2) AS net_revenue,
                ROUND(SUM(gross_margin), 2) AS gross_margin,
                ROUND(SUM(gross_margin) * 100.0 / NULLIF(SUM(net_revenue), 0), 1) AS margin_pct
            FROM Orders_Fact
            WHERE order_date IS NOT NULL
            GROUP BY 1
        )
        SELECT *,
            ROUND((net_revenue - LAG(net_revenue) OVER (ORDER BY year)) * 100.0
                  / NULLIF(LAG(net_revenue) OVER (ORDER BY year), 0), 1) AS yoy_rev_growth_pct
        FROM yr ORDER BY year
        """,
    )

    results["quarter_channel"] = run_safe_query(
        con,
        """
        SELECT
            CONCAT(EXTRACT(YEAR FROM CAST(order_date AS DATE))::INT, '-Q', EXTRACT(QUARTER FROM CAST(order_date AS DATE))::INT) AS quarter,
            sales_channel,
            ROUND(SUM(net_revenue), 2) AS net_revenue,
            ROUND(SUM(gross_margin), 2) AS gross_margin
        FROM Orders_Fact
        WHERE order_date IS NOT NULL
        GROUP BY 1, 2 ORDER BY 1, net_revenue DESC
        """,
    )

    results["top_cities"] = run_safe_query(
        con,
        """
        SELECT destination_city, COUNT(DISTINCT order_id) AS orders,
               ROUND(SUM(net_revenue), 2) AS net_revenue
        FROM Orders_Fact
        WHERE destination_city IS NOT NULL
        GROUP BY 1 ORDER BY net_revenue DESC LIMIT 10
        """,
    )
    return results


# ==============================================================================
# REPORT 4: MONTH-ON-MONTH (MoM) CHANGE & VARIANCE
# ==============================================================================
def get_mom_report(con: duckdb.DuckDBPyConnection, tables: dict) -> dict:
    results = {}
    if "Orders_Fact" not in tables:
        return results

    results["mom_trend"] = run_safe_query(
        con,
        """
        WITH m AS (
            SELECT
                STRFTIME(CAST(order_date AS DATE), '%Y-%m') AS month,
                COUNT(DISTINCT order_id) AS total_orders,
                SUM(order_qty) AS units_sold,
                ROUND(SUM(net_revenue), 2) AS net_revenue,
                ROUND(SUM(gross_margin), 2) AS gross_margin,
                ROUND(SUM(gross_margin) * 100.0 / NULLIF(SUM(net_revenue), 0), 1) AS margin_pct
            FROM Orders_Fact
            WHERE order_date IS NOT NULL
            GROUP BY 1
        )
        SELECT *,
            ROUND(net_revenue - LAG(net_revenue) OVER (ORDER BY month), 2) AS mom_rev_diff,
            ROUND((net_revenue - LAG(net_revenue) OVER (ORDER BY month)) * 100.0
                  / NULLIF(LAG(net_revenue) OVER (ORDER BY month), 0), 1) AS mom_growth_pct
        FROM m ORDER BY month
        """,
    )
    return results


# ==============================================================================
# REPORT 5: STOCK & INVENTORY HEALTH
# ==============================================================================
def get_stock_report(con: duckdb.DuckDBPyConnection, tables: dict) -> dict:
    results = {}
    if "Orders_Fact" in tables:
        results["trending_skus"] = run_safe_query(
            con,
            """
            SELECT sku_code, COALESCE(MAX(product_name), sku_code) AS product_name,
                   SUM(order_qty) AS units_sold, ROUND(SUM(net_revenue), 2) AS net_revenue
            FROM Orders_Fact
            GROUP BY 1 ORDER BY units_sold DESC LIMIT 10
            """,
        )

    if "Inventory_Log" in tables:
        results["stock_status"] = run_safe_query(
            con,
            """
            SELECT stock_status, COUNT(*) AS sku_size_count, SUM(closing_stock) AS total_units
            FROM Inventory_Log
            GROUP BY 1 ORDER BY total_units DESC
            """,
        )
        results["low_stock"] = run_safe_query(
            con,
            """
            SELECT sku_code, age_size, opening_stock, stock_in, units_sold,
                   closing_stock, reorder_level, stock_status
            FROM Inventory_Log
            WHERE closing_stock <= reorder_level OR UPPER(stock_status) = 'REORDER'
            ORDER BY closing_stock ASC
            """,
        )
    return results


# ==============================================================================
# REPORT 6: RETURNS, RTO & PRODUCTION QC OPS
# ==============================================================================
def get_returns_qc_report(con: duckdb.DuckDBPyConnection, tables: dict) -> dict:
    results = {}
    if "Returns_Ledger" in tables:
        results["returns_by_channel"] = run_safe_query(
            con,
            """
            SELECT sales_channel,
                   COUNT(*) AS total_claims,
                   SUM(CASE WHEN UPPER(return_type) LIKE '%RTO%' THEN 1 ELSE 0 END) AS rto_count,
                   ROUND(SUM(gross_sale_value), 2) AS gross_value,
                   ROUND(SUM(net_payout), 2) AS net_payout
            FROM Returns_Ledger
            GROUP BY 1 ORDER BY total_claims DESC
            """,
        )
        results["return_reasons"] = run_safe_query(
            con,
            """
            SELECT COALESCE(return_reason, return_type) AS reason,
                   COUNT(*) AS claim_count,
                   ROUND(SUM(net_payout), 2) AS net_payout_impact
            FROM Returns_Ledger
            GROUP BY 1 ORDER BY claim_count DESC LIMIT 8
            """,
        )

    if "Production_QC" in tables:
        results["qc_lines"] = run_safe_query(
            con,
            """
            SELECT tailoring_line,
                   SUM(pieces_stitched) AS pieces_stitched,
                   SUM(pieces_passed) AS pieces_passed,
                   SUM(pieces_rejected) AS pieces_rejected,
                   ROUND(SUM(pieces_rejected) * 100.0 / NULLIF(SUM(pieces_stitched), 0), 2) AS defect_pct
            FROM Production_QC
            GROUP BY 1 ORDER BY defect_pct DESC
            """,
        )
        results["qc_skus"] = run_safe_query(
            con,
            """
            SELECT sku_code, tailoring_line,
                   SUM(pieces_rejected) AS pieces_rejected,
                   ROUND(SUM(pieces_rejected) * 100.0 / NULLIF(SUM(pieces_stitched), 0), 2) AS defect_pct
            FROM Production_QC
            GROUP BY 1, 2
            HAVING defect_pct > 5.0
            ORDER BY defect_pct DESC LIMIT 10
            """,
        )
    return results