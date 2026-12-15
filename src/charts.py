"""
================================================================================
FILE: src/charts.py
PURPOSE: Dynamic Power BI Style Chart Renderer & AI-Ranked Visual Selector.
         - Title rendered cleanly outside Plotly canvas (zero overlap ever!)
         - Legend placed neatly at bottom horizontal line
         - Bold high-contrast data labels
================================================================================
"""

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go

BRIGHT_PALETTE = [
    "#2563EB",  # Sapphire Blue
    "#10B981",  # Emerald Green
    "#F59E0B",  # Warm Amber
    "#7C3AED",  # Royal Violet
    "#F43F5E",  # Bright Coral Rose
    "#06B6D4",  # Cyan Teal
    "#EC4899",  # Magenta
]


def _apply_theme(
    fig: go.Figure,
    dark_mode: bool = False,
    height: int = 330,
) -> go.Figure:
    bg_color = "#1E293B" if dark_mode else "#FFFFFF"
    font_color = "#F8FAFC" if dark_mode else "#0F172A"
    grid_color = "#334155" if dark_mode else "#E2E8F0"

    fig.update_layout(
        paper_bgcolor=bg_color,
        plot_bgcolor=bg_color,
        font=dict(color=font_color, size=11),
        height=height,
        margin=dict(l=14, r=14, t=24, b=68),
        legend=dict(
            orientation="h",
            yanchor="top",
            y=-0.16,
            xanchor="center",
            x=0.5,
            font=dict(size=11, color=font_color),
        ),
        xaxis=dict(showgrid=False, linecolor=grid_color),
        yaxis=dict(showgrid=True, gridcolor=grid_color, zeroline=False),
    )
    return fig


def render_gauge_chart(
    value: float,
    target: float = 40.0,
    max_val: float = 100.0,
    suffix: str = "%",
    dark_mode: bool = False,
) -> go.Figure:
    font_color = "#F8FAFC" if dark_mode else "#0F172A"
    bg_color = "#1E293B" if dark_mode else "#FFFFFF"
    bar_col = "#10B981" if value >= target else ("#F59E0B" if value >= target * 0.7 else "#F43F5E")

    fig = go.Figure(
        go.Indicator(
            mode="gauge+number+delta",
            value=round(float(value), 1),
            number={"suffix": suffix, "font": {"size": 32, "color": font_color}},
            delta={"reference": target, "increasing": {"color": "#10B981"}, "decreasing": {"color": "#F43F5E"}},
            gauge={
                "axis": {"range": [0, max_val], "tickcolor": font_color},
                "bar": {"color": bar_col},
                "bgcolor": "#334155" if dark_mode else "#F1F5F9",
                "borderwidth": 0,
                "steps": [
                    {"range": [0, target * 0.7], "color": "rgba(244, 63, 94, 0.14)"},
                    {"range": [target * 0.7, target], "color": "rgba(245, 158, 11, 0.16)"},
                    {"range": [target, max_val], "color": "rgba(16, 185, 129, 0.16)"},
                ],
                "threshold": {"line": {"color": "#2563EB", "width": 3}, "thickness": 0.75, "value": target},
            },
        )
    )
    fig.update_layout(
        paper_bgcolor=bg_color,
        height=330,
        margin=dict(l=20, r=20, t=28, b=20),
    )
    return fig


def get_ranked_chart_options(df: pd.DataFrame, x_col: str, y_col: str, is_time_series: bool = False) -> list[str]:
    n_rows = len(df)
    if is_time_series:
        return ["Area Trend", "Combo (Bar + Line)", "Vertical Bar", "Smooth Line"]
    if n_rows <= 5:
        return ["Donut Chart", "Vertical Bar", "Horizontal Bar", "Funnel Chart"]
    return ["Horizontal Bar", "Vertical Bar", "Donut Chart", "Treemap"]


def render_dynamic_chart(
    df: pd.DataFrame,
    chart_type: str,
    x_col: str,
    y_col: str,
    secondary_y: str | None = None,
    color_col: str | None = None,
    dark_mode: bool = False,
) -> go.Figure:
    if df.empty:
        return _apply_theme(go.Figure(), dark_mode)

    if chart_type == "Combo (Bar + Line)" and secondary_y and secondary_y in df.columns:
        fig = go.Figure()
        fig.add_trace(
            go.Bar(
                x=df[x_col],
                y=df[y_col],
                name=y_col.replace("_", " ").title(),
                marker_color="#2563EB",
                text=[f"<b>{v:,.0f}</b>" for v in df[y_col]],
                textposition="outside",
                textfont=dict(size=11),
                cliponaxis=False,
            )
        )
        fig.add_trace(
            go.Scatter(
                x=df[x_col],
                y=df[secondary_y],
                name=secondary_y.replace("_", " ").title(),
                mode="lines+markers+text",
                text=[f"<b>{v:,.0f}</b>" for v in df[secondary_y]],
                textposition="top center",
                textfont=dict(size=11),
                line=dict(color="#10B981", width=3),
                marker=dict(size=8),
            )
        )
        return _apply_theme(fig, dark_mode)

    if chart_type == "Area Trend":
        fig = px.area(df, x=x_col, y=y_col, markers=True, color_discrete_sequence=["#2563EB"])
        fig.update_traces(
            fillcolor="rgba(37, 99, 235, 0.18)",
            line=dict(width=3),
            text=[f"<b>{v:,.0f}</b>" for v in df[y_col]],
            mode="lines+markers+text",
            textposition="top center",
            textfont=dict(size=11),
            cliponaxis=False,
        )
        return _apply_theme(fig, dark_mode)

    if chart_type == "Smooth Line":
        fig = px.line(df, x=x_col, y=y_col, markers=True, color=color_col, color_discrete_sequence=BRIGHT_PALETTE)
        fig.update_traces(line=dict(width=3, shape="spline"))
        return _apply_theme(fig, dark_mode)

    if chart_type == "Donut Chart":
        fig = px.pie(df, names=x_col, values=y_col, hole=0.50, color_discrete_sequence=BRIGHT_PALETTE)
        fig.update_traces(
            textposition="inside",
            texttemplate="<b>%{label}<br>%{percent}</b>",
            textfont=dict(size=11),
            insidetextorientation="horizontal",
        )
        return _apply_theme(fig, dark_mode)

    if chart_type == "Horizontal Bar":
        sorted_df = df.sort_values(by=y_col, ascending=True)
        fig = px.bar(
            sorted_df,
            x=y_col,
            y=x_col,
            orientation="h",
            color=color_col if color_col else x_col,
            color_discrete_sequence=BRIGHT_PALETTE,
        )
        fig.update_traces(
            texttemplate="<b>%{x:,.0f}</b>",
            textposition="outside",
            textfont=dict(size=11),
            cliponaxis=False,
        )
        fig.update_layout(showlegend=bool(color_col))
        return _apply_theme(fig, dark_mode)

    if chart_type == "Funnel Chart":
        sorted_df = df.sort_values(by=y_col, ascending=False)
        fig = px.funnel(sorted_df, x=y_col, y=x_col, color_discrete_sequence=BRIGHT_PALETTE)
        fig.update_traces(texttemplate="<b>%{value:,.0f}</b>", textfont=dict(size=12))
        return _apply_theme(fig, dark_mode)

    if chart_type == "Treemap":
        fig = px.treemap(df, path=[x_col], values=y_col, color_discrete_sequence=BRIGHT_PALETTE)
        fig.update_traces(texttemplate="<b>%{label}<br>%{value:,.0f}</b>", textfont=dict(size=12))
        return _apply_theme(fig, dark_mode)

    # Default: Vertical Bar
    fig = px.bar(
        df,
        x=x_col,
        y=y_col,
        color=color_col if color_col else x_col,
        barmode="group",
        color_discrete_sequence=BRIGHT_PALETTE,
    )
    fig.update_traces(
        texttemplate="<b>%{y:,.0f}</b>",
        textposition="outside",
        textfont=dict(size=11),
        cliponaxis=False,
    )
    fig.update_layout(showlegend=bool(color_col))
    return _apply_theme(fig, dark_mode)