"""
================================================================================
FILE: src/ai_engine.py
PURPOSE: Little Collars (Sita Apparel Pvt. Ltd.) — AI Root Cause Analysis (RCA)
         & General AI Business Assistant via NVIDIA NIM API (with 503 Fallback).
================================================================================
"""

import re
import duckdb
import pandas as pd
from openai import OpenAI

# Primary + Fallback NVIDIA NIM models (prevents Error 503 / 429 interruptions)
MODEL_FALLBACK_CHAIN = [
    "nvidia/nemotron-3-ultra-550b-a55b",
    "meta/llama-3.3-70b-instruct",
    "qwen/qwen2.5-coder-32b-instruct",
]
DEFAULT_MODEL = MODEL_FALLBACK_CHAIN[0]


def get_nvidia_client(api_key: str) -> OpenAI:
    return OpenAI(
        base_url="https://integrate.api.nvidia.com/v1",
        api_key=api_key.strip(),
    )


def _call_nvidia_with_fallback(
    client: OpenAI,
    messages: list[dict],
    temperature: float = 0.2,
    max_tokens: int = 900,
    preferred_model: str = DEFAULT_MODEL,
) -> str:
    """Agar primary model 503/429 de toh automatically fallback model try karta hai."""
    models_to_try = [preferred_model] + [m for m in MODEL_FALLBACK_CHAIN if m != preferred_model]
    last_err = None
    for m_name in models_to_try:
        try:
            resp = client.chat.completions.create(
                model=m_name,
                messages=messages,
                temperature=temperature,
                max_tokens=max_tokens,
            )
            text = resp.choices[0].message.content or ""
            return re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()
        except Exception as e:
            last_err = e
            err_str = str(e)
            if any(code in err_str for code in ["503", "502", "504", "429", "410", "overloaded", "unavailable"]):
                continue
            raise e
    raise last_err


def build_schema_context(con: duckdb.DuckDBPyConnection, tables: dict) -> str:
    lines = []
    for t_name, df in tables.items():
        cols = ", ".join([f"{c} ({str(df[c].dtype)})" for c in df.columns])
        sample = df.head(2).to_dict(orient="records")
        lines.append(f"- Table `{t_name}` ({len(df)} rows): Columns = [{cols}] | Sample = {sample}")
    return "\n".join(lines)


def extract_safe_sql(raw_text: str) -> str:
    raw_text = re.sub(r"<think>.*?</think>", "", raw_text, flags=re.DOTALL).strip()
    match = re.search(r"```sql\s*(.*?)\s*```", raw_text, re.DOTALL | re.IGNORECASE)
    sql = match.group(1).strip() if match else raw_text.strip()
    sql = sql.rstrip(";")

    forbidden = ["DROP ", "DELETE ", "UPDATE ", "INSERT ", "ALTER ", "TRUNCATE ", "CREATE "]
    upper_sql = sql.upper()
    if not (upper_sql.startswith("SELECT") or upper_sql.startswith("WITH")):
        raise ValueError("Generated query is not a valid SELECT/WITH query.")
    for word in forbidden:
        if word in upper_sql:
            raise ValueError(f"Unsafe SQL keyword blocked: {word.strip()}")
    return sql


def run_ai_rca(
    api_key: str,
    problem_statement: str,
    con: duckdb.DuckDBPyConnection,
    tables: dict,
    model_name: str = DEFAULT_MODEL,
) -> dict:
    if not api_key:
        return {"error": "NVIDIA API Key `.streamlit/secrets.toml` mein missing hai."}
    if not tables or con is None:
        return {"error": "Pehle left sidebar se Excel/CSV files upload karke Process karein."}

    client = get_nvidia_client(api_key)
    schema_info = build_schema_context(con, tables)

    sql_system_prompt = (
        "You are a senior DuckDB SQL Data Engineer for Sita Apparel Pvt. Ltd. (Little Collars). "
        "Given the DuckDB table schemas below and a business problem, write ONE read-only DuckDB SELECT query "
        "to extract exact metrics proving the root cause. Return ONLY a ```sql ... ``` block.\n\n"
        f"Available Tables:\n{schema_info}"
    )

    try:
        raw_sql = _call_nvidia_with_fallback(
            client,
            messages=[
                {"role": "system", "content": sql_system_prompt},
                {"role": "user", "content": f"Business Problem: {problem_statement}"},
            ],
            temperature=0.1,
            max_tokens=500,
            preferred_model=model_name,
        )
        generated_sql = extract_safe_sql(raw_sql)
    except Exception as e:
        return {"error": f"SQL Generation failed: {str(e)}"}

# Execute SQL with 1 automatic AI syntax self-repair retry if DuckDB throws a Parser/Binder error
    evidence_df = None
    last_sql_err = None
    for attempt in range(2):
        try:
            evidence_df = con.execute(generated_sql).df()
            last_sql_err = None
            break
        except Exception as e:
            last_sql_err = str(e)
            if attempt == 0:
                try:
                    fix_raw = _call_nvidia_with_fallback(
                        client,
                        messages=[
                            {"role": "system", "content": sql_system_prompt},
                            {
                                "role": "user",
                                "content": (
                                    f"Business Problem: {problem_statement}\n\n"
                                    f"Your previous DuckDB SQL failed:\n```sql\n{generated_sql}\n```\n"
                                    f"DuckDB Error: {last_sql_err}\n\n"
                                    "Fix the SQL syntax/column error and return ONLY the corrected ```sql ... ``` block."
                                ),
                            },
                        ],
                        temperature=0.0,
                        max_tokens=500,
                        preferred_model=model_name,
                    )
                    generated_sql = extract_safe_sql(fix_raw)
                except Exception:
                    break

    if last_sql_err is not None or evidence_df is None:
        return {"error": f"SQL Execution error: {last_sql_err}", "sql": generated_sql}

    rca_system_prompt = (
        "You are a Chief Business Analyst for Little Collars (Sita Apparel Pvt. Ltd., Kolkata). "
        "Reply in the exact same language as the user's Problem Statement (English for English, clean Hinglish for Hinglish) "
        "with 3 structured sections:\n"
        "### 1. 🔍 Exact Root Cause (Data-Backed)\n"
        "### 2. 💰 Financial / Operational Impact\n"
        "### 3. ✅ Actionable Solutions (Next Steps)"
    )
    rca_user_prompt = (
        f"Problem Statement: {problem_statement}\n\n"
        f"SQL Query Executed:\n{generated_sql}\n\n"
        f"Query Result (Top 25 rows):\n{evidence_df.head(25).to_markdown(index=False)}"
    )

    try:
        final_analysis = _call_nvidia_with_fallback(
            client,
            messages=[
                {"role": "system", "content": rca_system_prompt},
                {"role": "user", "content": rca_user_prompt},
            ],
            temperature=0.3,
            max_tokens=1000,
            preferred_model=model_name,
        )
    except Exception as e:
        return {"error": f"RCA Explanation failed: {str(e)}", "sql": generated_sql, "data": evidence_df}

    return {"analysis": final_analysis, "sql": generated_sql, "data": evidence_df}


def run_general_chat(
    api_key: str,
    chat_history: list[dict],
    model_name: str = DEFAULT_MODEL,
) -> str:
    if not api_key:
        return "⚠️ NVIDIA API Key `.streamlit/secrets.toml` mein configure karein."

    client = get_nvidia_client(api_key)
    system_msg = {
        "role": "system",
        "content": (
            "You are a helpful AI Business & Analytics Assistant for Sita Apparel Pvt. Ltd. (Little Collars, "
            "a kids ethnic and party wear brand in Kolkata). Help with Excel formulas, SQL doubts, "
            "business emails, marketplace strategy (Myntra, Nykaa Fashion, FirstCry, D2C), and general queries. "
            "Reply strictly in the same language the user writes in (English or Hinglish)."
        ),
    }

    try:
        return _call_nvidia_with_fallback(
            client,
            messages=[system_msg] + chat_history[-10:],
            temperature=0.5,
            max_tokens=800,
            preferred_model=model_name,
        )
    except Exception as e:
        return f"⚠️ API Error: {str(e)}"