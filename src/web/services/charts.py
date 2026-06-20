"""
Plotly chart builders — return JSON strings for client-side rendering.
All charts use the plotly_dark template with custom accent colors.
"""

import json
import logging

import numpy as np
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import plotly.express as px

log = logging.getLogger(__name__)

BUY_COLOR  = "#1DB954"
SELL_COLOR = "#FF4B4B"
HOLD_COLOR = "#FFA500"
EMA20_COLOR = "#FFA500"
EMA50_COLOR = "#4FC3F7"
EMA200_COLOR = "#CE93D8"

_DARK_LAYOUT = dict(
    paper_bgcolor = "rgba(0,0,0,0)",
    plot_bgcolor  = "rgba(0,0,0,0)",
    font          = dict(color="#CFCFCF", family="Inter,sans-serif"),
    margin        = dict(l=0, r=0, t=30, b=0),
    legend        = dict(bgcolor="rgba(0,0,0,0)", font_color="#aaa"),
    xaxis         = dict(gridcolor="#1e2332", showgrid=True, zeroline=False,
                         rangeslider_visible=False),
    yaxis         = dict(gridcolor="#1e2332", showgrid=True, zeroline=False),
)


def _fig_json(fig: go.Figure) -> str:
    return fig.to_json()


def _agg_ohlcv(df: pd.DataFrame, freq: str) -> pd.DataFrame:
    """Resample OHLCV to weekly or monthly."""
    df = df.copy()
    df = df.set_index("date")
    ohlcv = df[["open","high","low","close","volume"]].resample(freq).agg({
        "open": "first", "high": "max", "low": "min",
        "close": "last", "volume": "sum"
    }).dropna()
    ohlcv.index.name = "date"
    ohlcv = ohlcv.reset_index()
    return ohlcv


def _heikin_ashi(df: pd.DataFrame) -> pd.DataFrame:
    ha = df.copy()
    ha["close"] = (df["open"] + df["high"] + df["low"] + df["close"]) / 4
    ha["open"]  = (df["open"].shift(1) + df["close"].shift(1)) / 2
    ha["open"].iloc[0] = df["open"].iloc[0]
    ha["high"]  = ha[["open","close","high"]].max(axis=1)
    ha["low"]   = ha[["open","close","low"]].min(axis=1)
    return ha


def build_nifty_chart(nifty_df: pd.DataFrame) -> str:
    df = nifty_df.copy()
    fig = go.Figure()
    fig.add_trace(go.Scatter(
        x=df["date"], y=df["close"], name="Nifty 50",
        line=dict(color=BUY_COLOR, width=2),
        fill="tozeroy", fillcolor="rgba(29,185,84,0.08)",
    ))
    layout = {**_DARK_LAYOUT, "height": 300, "margin": dict(l=0,r=0,t=10,b=0)}
    fig.update_layout(**layout)
    return _fig_json(fig)


def build_stock_chart(
    df: pd.DataFrame,
    chart_type: str = "candlestick",
    agg: str = "D",
    show_ema20: bool = True,
    show_ema50: bool = True,
    show_ema200: bool = True,
    show_bb: bool = False,
    show_volume: bool = True,
    show_rsi: bool = True,
    show_macd: bool = False,
    show_atr: bool = False,
    compare_df: pd.DataFrame | None = None,
    compare_label: str = "",
    trades_df: pd.DataFrame | None = None,
) -> str:
    """Build the main stock explorer chart — returns Plotly JSON string."""
    if agg == "W":
        df = _agg_ohlcv(df, "W")
    elif agg == "M":
        df = _agg_ohlcv(df, "ME")

    if chart_type == "heikin_ashi":
        plot_df = _heikin_ashi(df)
    else:
        plot_df = df

    # Figure rows
    row_heights = [0.55]
    row_specs   = [{}]
    if show_volume:
        row_heights.append(0.15); row_specs.append({})
    if show_rsi:
        row_heights.append(0.15); row_specs.append({})
    if show_macd:
        row_heights.append(0.15); row_specs.append({})

    n_rows = len(row_heights)
    subplot_titles = [""] * n_rows
    fig = make_subplots(rows=n_rows, cols=1, shared_xaxes=True,
                        row_heights=row_heights, vertical_spacing=0.02,
                        subplot_titles=subplot_titles)

    # ── Main chart ─────────────────────────────────────────────────────────────
    row = 1
    if chart_type == "line":
        fig.add_trace(go.Scatter(
            x=plot_df["date"], y=plot_df["close"], name="Close",
            line=dict(color=BUY_COLOR, width=1.8),
        ), row=row, col=1)
    else:
        fig.add_trace(go.Candlestick(
            x=plot_df["date"], open=plot_df["open"], high=plot_df["high"],
            low=plot_df["low"], close=plot_df["close"],
            name=chart_type.replace("_"," ").title(),
            increasing=dict(line_color=BUY_COLOR, fillcolor="rgba(29,185,84,0.7)"),
            decreasing=dict(line_color=SELL_COLOR, fillcolor="rgba(255,75,75,0.7)"),
        ), row=row, col=1)

    # EMAs (use full df, not resampled, for better EMA accuracy)
    ema_src = df  # raw daily for indicator columns
    if show_ema20 and "ema_20" in ema_src.columns:
        fig.add_trace(go.Scatter(x=ema_src["date"], y=ema_src["ema_20"],
            name="EMA 20", line=dict(color=EMA20_COLOR, width=1.3)), row=row, col=1)
    if show_ema50 and "ema_50" in ema_src.columns:
        fig.add_trace(go.Scatter(x=ema_src["date"], y=ema_src["ema_50"],
            name="EMA 50", line=dict(color=EMA50_COLOR, width=1.3)), row=row, col=1)
    if show_ema200 and "ema_200" in ema_src.columns:
        fig.add_trace(go.Scatter(x=ema_src["date"], y=ema_src["ema_200"],
            name="EMA 200", line=dict(color=EMA200_COLOR, width=1.5)), row=row, col=1)

    # Bollinger Bands
    if show_bb and "bb_upper" in ema_src.columns:
        fig.add_trace(go.Scatter(x=ema_src["date"], y=ema_src["bb_upper"],
            line=dict(color="rgba(200,200,200,0.3)", width=1),
            name="BB Upper", showlegend=False), row=row, col=1)
        fig.add_trace(go.Scatter(x=ema_src["date"], y=ema_src["bb_lower"],
            line=dict(color="rgba(200,200,200,0.3)", width=1),
            fill="tonexty", fillcolor="rgba(200,200,200,0.04)",
            name="BB Lower", showlegend=False), row=row, col=1)

    # Compare line
    if compare_df is not None and not compare_df.empty:
        # Normalise to same start = 100
        base = plot_df["close"].iloc[0]
        compare_base = compare_df["close"].iloc[0]
        normalised = compare_df["close"] / compare_base * base
        fig.add_trace(go.Scatter(
            x=compare_df["date"], y=normalised, name=compare_label or "Compare",
            line=dict(color="#888", width=1.5, dash="dot"),
        ), row=row, col=1)

    # Trade entry / exit markers
    if trades_df is not None and not trades_df.empty:
        entries = trades_df[trades_df["entry_date"].isin(df["date"])]
        exits   = trades_df[trades_df["exit_date"].isin(df["date"])]
        if not entries.empty:
            entry_prices = df.set_index("date")["open"].reindex(entries["entry_date"])
            fig.add_trace(go.Scatter(
                x=entries["entry_date"], y=entry_prices.values,
                mode="markers", name="Entry",
                marker=dict(symbol="triangle-up", size=12, color=BUY_COLOR),
                customdata=entries[["return_pct","days_held"]].values,
                hovertemplate="Entry: ₹%{y:.2f}<br>Return: %{customdata[0]:.2f}%<br>Days: %{customdata[1]}<extra></extra>",
            ), row=row, col=1)
        if not exits.empty:
            exit_prices = df.set_index("date")["open"].reindex(exits["exit_date"])
            fig.add_trace(go.Scatter(
                x=exits["exit_date"], y=exit_prices.values,
                mode="markers", name="Exit",
                marker=dict(symbol="triangle-down", size=12, color=SELL_COLOR),
                customdata=exits[["return_pct"]].values,
                hovertemplate="Exit: ₹%{y:.2f}<br>Return: %{customdata[0]:.2f}%<extra></extra>",
            ), row=row, col=1)

    # ── Volume ─────────────────────────────────────────────────────────────────
    if show_volume:
        row += 1
        vol_colors = [BUY_COLOR if c >= o else SELL_COLOR
                      for c, o in zip(plot_df["close"], plot_df["open"])]
        fig.add_trace(go.Bar(
            x=plot_df["date"], y=plot_df["volume"], name="Volume",
            marker_color=vol_colors, opacity=0.65, showlegend=False,
        ), row=row, col=1)
        if "vol_ma" in ema_src.columns:
            fig.add_trace(go.Scatter(
                x=ema_src["date"], y=ema_src["vol_ma"], name="Vol MA",
                line=dict(color=HOLD_COLOR, width=1.2), showlegend=False,
            ), row=row, col=1)

    # ── RSI ────────────────────────────────────────────────────────────────────
    if show_rsi and "rsi_14" in ema_src.columns:
        row += 1
        fig.add_trace(go.Scatter(
            x=ema_src["date"], y=ema_src["rsi_14"], name="RSI (14)",
            line=dict(color=HOLD_COLOR, width=1.5), showlegend=False,
        ), row=row, col=1)
        fig.add_hrect(y0=70, y1=100, fillcolor="rgba(255,75,75,0.07)", line_width=0, row=row, col=1)
        fig.add_hrect(y0=0, y1=30,   fillcolor="rgba(29,185,84,0.07)", line_width=0, row=row, col=1)
        fig.add_hline(y=70, line_dash="dot", line_color=SELL_COLOR, line_width=1, row=row, col=1)
        fig.add_hline(y=30, line_dash="dot", line_color=BUY_COLOR,  line_width=1, row=row, col=1)
        fig.update_yaxes(range=[0, 100], row=row, col=1)

    # ── MACD ───────────────────────────────────────────────────────────────────
    if show_macd and "macd" in ema_src.columns:
        row += 1
        hist_colors = [BUY_COLOR if v >= 0 else SELL_COLOR for v in ema_src["macd_hist"]]
        fig.add_trace(go.Bar(
            x=ema_src["date"], y=ema_src["macd_hist"],
            marker_color=hist_colors, name="Histogram", showlegend=False,
        ), row=row, col=1)
        fig.add_trace(go.Scatter(
            x=ema_src["date"], y=ema_src["macd"], name="MACD",
            line=dict(color=EMA50_COLOR, width=1.3), showlegend=False,
        ), row=row, col=1)
        fig.add_trace(go.Scatter(
            x=ema_src["date"], y=ema_src["macd_signal"], name="Signal",
            line=dict(color=HOLD_COLOR, width=1.3), showlegend=False,
        ), row=row, col=1)

    # ── Layout ─────────────────────────────────────────────────────────────────
    h = 450 + (show_volume + show_rsi + show_macd) * 140
    base_layout = dict(**_DARK_LAYOUT)
    base_layout["height"] = h
    base_layout["legend"] = dict(orientation="h", y=1.02, bgcolor="rgba(0,0,0,0)")
    base_layout["xaxis"]  = dict(showgrid=False, rangeslider_visible=False)
    fig.update_layout(**base_layout)
    for r in range(1, n_rows + 1):
        fig.update_yaxes(gridcolor="#1e2332", row=r, col=1)
        fig.update_xaxes(showgrid=False, row=r, col=1)

    return _fig_json(fig)


def build_equity_curve(equity_curves: dict, height: int = 380) -> str:
    """Overlay equity curves for multiple strategies."""
    COLORS = {
        "Buy & Hold":        "#888",
        "EMA Cross":         BUY_COLOR,
        "ADX EMA Cross":     "#26C6DA",
        "SuperTrend":        "#FF9800",
        "Mean Reversion":    "#4FC3F7",
        "Z-Score Reversion": "#BA68C8",
        "Breakout":          HOLD_COLOR,
        "Donchian":          "#EF5350",
        "52W Momentum":      "#66BB6A",
    }
    fig = go.Figure()
    for name, equity in equity_curves.items():
        if equity is not None and not equity.empty:
            fig.add_trace(go.Scatter(
                x=equity.index, y=equity.values, name=name,
                line=dict(color=COLORS.get(name, "#fff"), width=2),
            ))
    layout = dict(**_DARK_LAYOUT)
    layout["height"] = height
    layout["legend"] = dict(orientation="h", y=1.02, bgcolor="rgba(0,0,0,0)")
    layout["yaxis"]  = dict(gridcolor="#1e2332", title="Portfolio Value (₹)")
    layout["xaxis"]  = dict(gridcolor="#1e2332")
    fig.update_layout(**layout)
    return _fig_json(fig)


def _hex_rgba(hex_color: str, alpha: float = 0.15) -> str:
    h = hex_color.lstrip("#")
    r, g, b = int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)
    return f"rgba({r},{g},{b},{alpha})"


def build_drawdown_chart(equity_curves: dict, height: int = 200) -> str:
    fig = go.Figure()
    COLORS = {
        "Buy & Hold":        "#888888",
        "EMA Cross":         BUY_COLOR,
        "ADX EMA Cross":     "#26C6DA",
        "SuperTrend":        "#FF9800",
        "Mean Reversion":    "#4FC3F7",
        "Z-Score Reversion": "#BA68C8",
        "Breakout":          HOLD_COLOR,
        "Donchian":          "#EF5350",
        "52W Momentum":      "#66BB6A",
    }
    for name, equity in equity_curves.items():
        if equity is None or equity.empty:
            continue
        roll_max = equity.cummax()
        dd = (equity - roll_max) / roll_max * 100
        c = COLORS.get(name, "#888888")
        fig.add_trace(go.Scatter(
            x=dd.index, y=dd.values, name=name,
            line=dict(color=c, width=1.5),
            fill="tozeroy", fillcolor=_hex_rgba(c, 0.15),
        ))
    layout = dict(**_DARK_LAYOUT)
    layout["height"] = height
    layout["yaxis"]  = dict(gridcolor="#1e2332", title="Drawdown (%)", autorange=True)
    layout["xaxis"]  = dict(gridcolor="#1e2332")
    layout["showlegend"] = False
    fig.update_layout(**layout)
    return _fig_json(fig)


def build_monthly_heatmap(equity: pd.Series, height: int = 300) -> str:
    """Monthly return heatmap from an equity curve."""
    rets = equity.resample("ME").last().pct_change().dropna() * 100
    rets.index = pd.to_datetime(rets.index)

    months = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"]
    years  = sorted(rets.index.year.unique())
    z = []
    for yr in years:
        row = []
        for m in range(1, 13):
            mask = (rets.index.year == yr) & (rets.index.month == m)
            row.append(float(rets[mask].iloc[0]) if mask.any() else None)
        z.append(row)

    fig = go.Figure(go.Heatmap(
        z=z, x=months, y=[str(y) for y in years],
        colorscale=[[0,"#FF4B4B"],[0.5,"#1e2332"],[1,"#1DB954"]],
        zmid=0,
        text=[[f"{v:.1f}%" if v is not None else "" for v in row] for row in z],
        texttemplate="%{text}", textfont_size=10,
        hovertemplate="Year %{y}, %{x}: %{z:.2f}%<extra></extra>",
        showscale=False,
    ))
    layout = dict(**_DARK_LAYOUT)
    layout["height"] = height
    layout["margin"] = dict(l=40, r=0, t=20, b=0)
    layout["xaxis"]  = dict(showgrid=False)
    layout["yaxis"]  = dict(showgrid=False)
    fig.update_layout(**layout)
    return _fig_json(fig)


def build_sector_treemap(sector_data: list) -> str:
    df = pd.DataFrame(sector_data) if sector_data else pd.DataFrame()
    if df.empty:
        return "{}"
    fig = px.treemap(
        df, path=["sector"], values="count", color="avg_score",
        color_continuous_scale=[[0,"#FF4B4B"],[0.5,"#1e2332"],[1,"#1DB954"]],
        color_continuous_midpoint=0,
        custom_data=["avg_score","buy","sell"],
    )
    fig.update_traces(
        texttemplate="<b>%{label}</b><br>Score: %{customdata[0]:.0f}",
        textfont_size=12,
    )
    layout = dict(**_DARK_LAYOUT)
    layout["height"] = 380
    layout["margin"] = dict(l=0, r=0, t=10, b=0)
    layout["coloraxis_showscale"] = False
    fig.update_layout(**layout)
    return _fig_json(fig)


def build_strategy_wins_chart(win_counts: dict) -> str:
    """Horizontal bar — how many top picks each strategy is 'best' for."""
    if not win_counts:
        return "{}"
    STRAT_COLORS = {
        "EMA Cross":          "#1DB954",
        "ADX EMA Cross":      "#26C6DA",
        "SuperTrend":         "#FF9800",
        "Mean Reversion":     "#4FC3F7",
        "Z-Score Reversion":  "#BA68C8",
        "Breakout":           "#FFA726",
        "Donchian":           "#EF5350",
        "52W Momentum":       "#66BB6A",
    }
    strats = list(win_counts.keys())
    counts = list(win_counts.values())
    colors = [STRAT_COLORS.get(s, "#888") for s in strats]

    fig = go.Figure(go.Bar(
        x=counts, y=strats, orientation="h",
        marker_color=colors,
        text=counts, textposition="outside",
        textfont=dict(color="#ccc", size=11),
    ))
    layout = {**_DARK_LAYOUT, "height": max(180, len(strats) * 32 + 60),
              "title": dict(text="Strategy Wins", font=dict(size=13)),
              "margin": dict(l=0, r=40, t=40, b=0),
              "xaxis": dict(showgrid=False, showticklabels=False),
              "yaxis": dict(showgrid=False)}
    fig.update_layout(**layout)
    return _fig_json(fig)


def build_reco_sector_chart(sector_counts: dict) -> str:
    """Donut showing sector distribution of top recommendations."""
    if not sector_counts:
        return "{}"
    sectors = list(sector_counts.keys())
    counts  = list(sector_counts.values())

    fig = go.Figure(go.Pie(
        labels=sectors, values=counts,
        hole=0.55, textinfo="label+percent",
        textfont_size=11,
        marker=dict(line=dict(color="#111520", width=2)),
    ))
    layout = {**_DARK_LAYOUT, "height": max(220, len(sectors) * 18 + 80),
              "title": dict(text="Sector Distribution", font=dict(size=13)),
              "showlegend": False,
              "margin": dict(l=0, r=0, t=40, b=10)}
    fig.update_layout(**layout)
    return _fig_json(fig)


def build_signal_donut(n_buy: int, n_sell: int, n_hold: int, total: int) -> str:
    fig = go.Figure(go.Pie(
        labels=["BUY", "SELL", "HOLD"],
        values=[n_buy, n_sell, n_hold],
        hole=0.65,
        textinfo="label+percent",
        marker_colors=[BUY_COLOR, SELL_COLOR, HOLD_COLOR],
        textfont_size=12,
    ))
    fig.add_annotation(text=f"<b>{total}</b><br>stocks",
        x=0.5, y=0.5, showarrow=False, font=dict(size=13, color="#fff"))
    layout = dict(**_DARK_LAYOUT)
    layout["height"]     = 280
    layout["showlegend"] = False
    layout["margin"]     = dict(l=10, r=10, t=10, b=10)
    fig.update_layout(**layout)
    return _fig_json(fig)
