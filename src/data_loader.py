"""
================================================================================
FILE: src/data_loader.py
PURPOSE: User ke uploaded Excel/CSV files ko read karna, alag-alag column names
         ko standardize karna, missing formulas calculate karna, aur in-memory
         DuckDB database mein load karna.
================================================================================
"""

import re
import duckdb
import numpy as np
import pandas as pd


# ==============================================================================
# BLOCK 1: COLUMN NAME NORMALIZER & SYNONYM MAPPER
# Kaam: Excel ke messy headers (jaise 'Unit MRP (VLOOKUP)', 'Gross Margin (₹)')
#       aur alag-alag files ke synonyms (jaise 'Platform' -> 'sales_channel')
#       ko ek standard SQL column name mein convert karna.
# ==============================================================================
COLUMN_ALIASES = {
    # Orders / Sales Aliases
    "order_no": "order_id",
    "order_number": "order_id",
    "txn_id": "order_id",
    "date": "order_date",
    "sale_date": "order_date",
    "customer_buyer_name": "customer_name",
    "buyer_name": "customer_name",
    "client_name": "customer_name",
    "platform": "sales_channel",
    "marketplace": "sales_channel",
    "channel": "sales_channel",
    "sku": "sku_code",
    "item_code": "sku_code",
    "style_code": "sku_code",
    "size": "age_size",
    "age_group": "age_size",
    "qty": "order_qty",
    "quantity": "order_qty",
    "units_sold": "order_qty",
    "cost_price": "unit_cost",
    "unit_manufacturing_cost": "unit_cost",
    "mrp": "unit_mrp",
    "selling_price": "unit_mrp",
    "discount": "discount_pct",
    "status": "dispatch_status",
    "order_status": "dispatch_status",
    "courier": "courier_partner",
    "city": "destination_city",
    "total_sales": "net_revenue",
    "net_sales": "net_revenue",
    "final_amount": "net_revenue",
    # Inventory Aliases
    "damaged_qc_reject": "damaged_qty",
    "damaged_units": "damaged_qty",
    "warehouse": "warehouse_unit",
    "location": "warehouse_unit",
    # Returns Aliases
    "invoice_no": "invoice_id",
    "return_reason": "return_rto_reason",
    "reason": "return_rto_reason",
    "selling_price_unit": "selling_price_per_unit",
    # QC Aliases
    "rejected_rework_qty": "rejected_qty",
    "stitched_qty": "batch_stitched_qty",
    "passed_qty": "qc_passed_qty",
    # Channel Master Aliases
    "payment_gateway_fee_pct": "pg_fee_pct",
}


def normalize_col(col_name: str) -> str:
    col = str(col_name).strip().lower()
    col = re.sub(r"\(.*?\)", "", col)  # Brackets aur unke andar ka text hatata hai
    col = col.replace("%", "pct").replace("/", "_").replace("-", "_")
    col = re.sub(r"[^a-z0-9_]+", "_", col)
    col = re.sub(r"_+", "_", col).strip("_")
    return COLUMN_ALIASES.get(col, col)  # Synonym match hone par standard naam deta hai


# ==============================================================================
# BLOCK 2: CHANNEL NAME STANDARDIZER
# Kaam: 'LITTLECOLLARS.COM', 'myntra ', 'nykaa' jaise case/space variations ko
#       ek uniform channel naam dena.
# ==============================================================================
def standardize_channel(series: pd.Series) -> pd.Series:
    channel_map = {
        "littlecollars.com": "LittleCollars.com",
        "little collars": "LittleCollars.com",
        "website": "LittleCollars.com",
        "myntra": "Myntra",
        "nykaa fashion": "Nykaa Fashion",
        "nykaa": "Nykaa Fashion",
        "b2b wholesale": "B2B Wholesale",
        "b2b": "B2B Wholesale",
        "firstcry": "FirstCry",
        "ajio": "Ajio",
    }
    return (
        series.astype(str)
        .str.strip()
        .str.lower()
        .map(channel_map)
        .fillna(series.astype(str).str.strip())
    )


# ==============================================================================
# BLOCK 3: SMART TABLE DETECTOR (7-TABLE ARCHITECTURE)
# Kaam: Sheet ke columns check karke khud pehchanna ki uploaded sheet
#       7 core tables mein se kaunsi table hai (bina file name par depend kiye).
# ==============================================================================
def detect_table_type(df: pd.DataFrame) -> str | None:
    cols = set(df.columns)

    if {"order_id", "sku_code"}.issubset(cols) and (
        "order_date" in cols or "order_qty" in cols
    ):
        return "Orders_Fact"
    if {"invoice_id", "order_outcome"}.issubset(cols) or {
        "invoice_id",
        "return_rto_reason",
    }.issubset(cols):
        return "Returns_Ledger"
    if {"stock_log_id", "opening_stock"}.issubset(cols) or {
        "warehouse_unit",
        "reorder_level",
    }.issubset(cols):
        return "Inventory_Log"
    if {"batch_id", "tailoring_line"}.issubset(cols) or {
        "batch_stitched_qty",
        "qc_passed_qty",
    }.issubset(cols):
        return "Production_QC"
    if {"sku_code", "fabric_type"}.issubset(cols) or (
        {"sku_code", "product_name", "target_margin_pct"}.issubset(cols)
        and "order_id" not in cols
    ):
        return "SKU_Master"
    if {"sales_channel", "marketplace_commission_pct"}.issubset(cols) or {
        "sales_channel",
        "reverse_logistics_penalty",
    }.issubset(cols):
        return "Channel_Master"
    if {"customer_id", "buyer_type"}.issubset(cols) or (
        {"customer_id", "customer_name"}.issubset(cols) and "order_id" not in cols
    ):
        return "Customer_Master"

    return None


# ==============================================================================
# BLOCK 4: INDIVIDUAL TABLE CLEANERS & AUTO-CALCULATORS
# Kaam: Har table ki duplicate rows hatana, dates/numbers fix karna, aur agar
#       Excel mein formulas blank hain (jaise Net Revenue, Margin, Net Payout,
#       Defect %) toh unhe automatically calculate karna.
# ==============================================================================
def clean_orders(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    if "order_date" in df.columns:
        df = df.dropna(subset=["order_date", "sku_code"])
    for col in [
        "order_id",
        "customer_name",
        "sales_channel",
        "sku_code",
        "age_size",
        "dispatch_status",
        "courier_partner",
        "destination_city",
    ]:
        if col in df.columns:
            df[col] = df[col].astype(str).str.strip()

    if "sales_channel" in df.columns:
        df["sales_channel"] = standardize_channel(df["sales_channel"])
    if "sku_code" in df.columns:
        df["sku_code"] = (
            df["sku_code"].str.upper().replace({"LC-ERR-999": "LC-ETH-101"})
        )
    if "order_id" in df.columns:
        df = df.drop_duplicates(subset=["order_id"], keep="first")
    if "order_date" in df.columns:
        df["order_date"] = pd.to_datetime(df["order_date"], errors="coerce")
        df = df.dropna(subset=["order_date"])
    if "order_qty" in df.columns:
        df["order_qty"] = pd.to_numeric(df["order_qty"], errors="coerce").fillna(1).astype(int)

    for num_col in [
        "unit_cost",
        "unit_mrp",
        "discount_pct",
        "gross_revenue",
        "net_revenue",
        "total_cost",
        "gross_margin",
        "gross_margin_pct",
    ]:
        if num_col in df.columns:
            df[num_col] = pd.to_numeric(df[num_col], errors="coerce")

    # Agar user ki sheet mein revenue/margin columns missing hain toh auto-calculate karein
    if "gross_revenue" not in df.columns and {"order_qty", "unit_mrp"}.issubset(df.columns):
        df["gross_revenue"] = df["order_qty"] * df["unit_mrp"]
    if "net_revenue" not in df.columns and "gross_revenue" in df.columns:
        disc = df["discount_pct"].fillna(0) if "discount_pct" in df.columns else 0
        df["net_revenue"] = df["gross_revenue"] * (1 - disc)
    if "total_cost" not in df.columns and {"order_qty", "unit_cost"}.issubset(df.columns):
        df["total_cost"] = df["order_qty"] * df["unit_cost"]
    if "gross_margin" not in df.columns and {"net_revenue", "total_cost"}.issubset(df.columns):
        df["gross_margin"] = df["net_revenue"] - df["total_cost"]

    return df


def clean_sku(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    if "sku_code" in df.columns:
        df["sku_code"] = df["sku_code"].astype(str).str.strip().str.upper()
        df = df.drop_duplicates(subset=["sku_code"], keep="first")
    return df


def clean_inventory(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    if "log_date" in df.columns:
        df["log_date"] = pd.to_datetime(df["log_date"], errors="coerce")
    for c in [
        "opening_stock",
        "factory_inward_qty",
        "dispatched_qty",
        "damaged_qty",
        "reorder_level",
    ]:
        if c in df.columns:
            df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0).astype(int)

    if {"opening_stock", "factory_inward_qty", "dispatched_qty", "damaged_qty"}.issubset(
        df.columns
    ):
        df["closing_stock"] = (
            df["opening_stock"]
            + df["factory_inward_qty"]
            - df["dispatched_qty"]
            - df["damaged_qty"]
        )
    if {"closing_stock", "reorder_level"}.issubset(df.columns):
        df["stock_status"] = np.where(
            df["closing_stock"] <= df["reorder_level"], "REORDER", "OK"
        )
    return df


def clean_channel(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    if "sales_channel" in df.columns:
        df["sales_channel"] = standardize_channel(df["sales_channel"])
        df = df.drop_duplicates(subset=["sales_channel"], keep="first")
    return df


def clean_returns(df: pd.DataFrame, channel_df: pd.DataFrame | None = None) -> pd.DataFrame:
    df = df.copy()
    if "invoice_date" in df.columns:
        df["invoice_date"] = pd.to_datetime(df["invoice_date"], errors="coerce")
    if "sales_channel" in df.columns:
        df["sales_channel"] = standardize_channel(df["sales_channel"])
    if "sku_code" in df.columns:
        df["sku_code"] = df["sku_code"].astype(str).str.strip().str.upper()
    if "payment_mode" in df.columns:
        df["payment_mode"] = df["payment_mode"].astype(str).str.strip()

    outcome_map = {
        "delivered": "Delivered",
        "customer return": "Customer Return",
        "rto (undelivered)": "RTO (Undelivered)",
        "rto": "RTO (Undelivered)",
        "size exchange": "Size Exchange",
    }
    if "order_outcome" in df.columns:
        df["order_outcome"] = (
            df["order_outcome"]
            .astype(str)
            .str.strip()
            .str.lower()
            .map(outcome_map)
            .fillna(df["order_outcome"].astype(str).str.strip())
        )
    if "return_rto_reason" in df.columns:
        df["return_rto_reason"] = (
            df["return_rto_reason"].fillna("None").replace({"none": "None", "nan": "None"})
        )
    if "invoice_id" in df.columns:
        df = df.drop_duplicates(subset=["invoice_id"], keep="first")

    default_rates = {
        "LittleCollars.com": (0.02, 110.0),
        "Myntra": (0.22, 145.0),
        "Nykaa Fashion": (0.20, 135.0),
        "B2B Wholesale": (0.05, 0.0),
        "FirstCry": (0.20, 130.0),
        "Ajio": (0.22, 140.0),
    }
    if channel_df is not None and not channel_df.empty:
        for _, r in channel_df.iterrows():
            ch = r["sales_channel"]
            tot_comm = float(r.get("marketplace_commission_pct", 0)) + float(
                r.get("pg_fee_pct", 0)
            )
            pen = float(r.get("reverse_logistics_penalty", 120))
            default_rates[ch] = (tot_comm, pen)

    if "net_payout" not in df.columns or df["net_payout"].isna().all():
        units = pd.to_numeric(df.get("units", 1), errors="coerce").fillna(1)
        sp = pd.to_numeric(df.get("selling_price_per_unit", 0), errors="coerce").fillna(0)
        ship = pd.to_numeric(df.get("shipping_charged", 0), errors="coerce").fillna(0)
        log_fee = pd.to_numeric(df.get("logistics_fee", 85), errors="coerce").fillna(85)

        comm_list = df["sales_channel"].map(lambda c: default_rates.get(c, (0.15, 120.0))[0])
        pen_list = df["sales_channel"].map(lambda c: default_rates.get(c, (0.15, 120.0))[1])
        df["commission_pct"] = comm_list

        gross_val = units * sp
        comm_amt = gross_val * comm_list

        payouts = []
        for i in range(len(df)):
            out = df["order_outcome"].iloc[i]
            if out == "Delivered":
                val = gross_val.iloc[i] + ship.iloc[i] - comm_amt.iloc[i] - log_fee.iloc[i]
            elif out == "Size Exchange":
                val = (
                    gross_val.iloc[i]
                    + ship.iloc[i]
                    - comm_amt.iloc[i]
                    - log_fee.iloc[i]
                    - (pen_list.iloc[i] * 0.5)
                )
            else:
                val = -log_fee.iloc[i] - pen_list.iloc[i]
            payouts.append(round(float(val), 2))

        df["net_payout"] = payouts
        df["reconciliation_flag"] = np.where(df["net_payout"] < 0, "LOSS ORDER", "SETTLED")

    return df


def clean_qc(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    if "production_date" in df.columns:
        df["production_date"] = pd.to_datetime(df["production_date"], errors="coerce")

    stitched = pd.to_numeric(df["batch_stitched_qty"], errors="coerce").fillna(0)
    passed = pd.to_numeric(df["qc_passed_qty"], errors="coerce").fillna(0)
    df["rejected_qty"] = (stitched - passed).astype(int)
    df["defect_rate_pct"] = np.where(
        stitched > 0, np.round(df["rejected_qty"] / stitched, 4), 0.0
    )
    df["qc_status_flag"] = np.where(
        df["defect_rate_pct"] > 0.05, "HIGH REJECTION", "PASS"
    )
    return df


# ==============================================================================
# BLOCK 5: MAIN ORCHESTRATOR (EXCEL/CSV -> CLEAN DATAFRAMES -> DUCKDB TABLES)
# Kaam: Ek ya multiple uploaded files ko loop karke saare sheets read karna,
#       same table type ko merge karna, aur DuckDB connection return karna.
# ==============================================================================
def load_files_into_duckdb(uploaded_files) -> tuple[duckdb.DuckDBPyConnection, dict]:
    raw_buckets: dict[str, list[pd.DataFrame]] = {}

    for file_obj in uploaded_files:
        fname = file_obj.name if hasattr(file_obj, "name") else str(file_obj)
        if fname.lower().endswith(".csv"):
            df = pd.read_csv(file_obj)
            df.columns = [normalize_col(c) for c in df.columns]
            t_type = detect_table_type(df)
            if t_type:
                raw_buckets.setdefault(t_type, []).append(df)
        else:
            xls = pd.ExcelFile(file_obj)
            for sheet in xls.sheet_names:
                df = pd.read_excel(xls, sheet_name=sheet)
                if df.empty or len(df.columns) < 3:
                    continue
                df.columns = [normalize_col(c) for c in df.columns]
                t_type = detect_table_type(df)
                if t_type:
                    raw_buckets.setdefault(t_type, []).append(df)

    merged_tables: dict[str, pd.DataFrame] = {}
    for t_type, dfs in raw_buckets.items():
        merged_tables[t_type] = pd.concat(dfs, ignore_index=True)

    if "Channel_Master" in merged_tables:
        merged_tables["Channel_Master"] = clean_channel(merged_tables["Channel_Master"])
    if "SKU_Master" in merged_tables:
        merged_tables["SKU_Master"] = clean_sku(merged_tables["SKU_Master"])
    if "Orders_Fact" in merged_tables:
        merged_tables["Orders_Fact"] = clean_orders(merged_tables["Orders_Fact"])
    if "Inventory_Log" in merged_tables:
        merged_tables["Inventory_Log"] = clean_inventory(merged_tables["Inventory_Log"])
    if "Returns_Ledger" in merged_tables:
        merged_tables["Returns_Ledger"] = clean_returns(
            merged_tables["Returns_Ledger"], merged_tables.get("Channel_Master")
        )
    if "Production_QC" in merged_tables:
        merged_tables["Production_QC"] = clean_qc(merged_tables["Production_QC"])

    # Agar Orders_Fact upload hua hai par Customer_Master nahi hai toh auto-derive karein
    if "Orders_Fact" in merged_tables and "Customer_Master" not in merged_tables:
        ord_df = merged_tables["Orders_Fact"]
        if {"customer_name", "destination_city", "sales_channel"}.issubset(ord_df.columns):
            cust_grp = ord_df.groupby(["customer_name", "destination_city"], as_index=False).agg(
                primary_channel=("sales_channel", lambda x: x.mode()[0]),
                first_order_date=("order_date", "min"),
            )
            cust_grp.insert(
                0, "customer_id", [f"CUST-LC-{1001 + i}" for i in range(len(cust_grp))]
            )
            cust_grp["buyer_type"] = np.where(
                cust_grp["primary_channel"] == "B2B Wholesale",
                "B2B Wholesale",
                "D2C Retail",
            )
            merged_tables["Customer_Master"] = cust_grp

    con = duckdb.connect(database=":memory:")
    for table_name, clean_df in merged_tables.items():
        con.register(table_name, clean_df)

    return con, merged_tables