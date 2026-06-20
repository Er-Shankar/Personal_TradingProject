"""
Indian Stock Trading Dashboard — v2
Run: streamlit run src/dashboard/app.py
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import plotly.express as px
from plotly.subplots import make_subplots
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.data.downloader import load_symbol
from src.data.universe import load_universe
from src.analysis.indicators import add_all_indicators
from src.analysis.screener import screen, PRESETS
from src.signals.generator import load_latest_signals
from src.backtest.runner import get_equity_curves, backtest_single_stock

# ── Page config ────────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="India Trading Dashboard",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Global CSS ─────────────────────────────────────────────────────────────────
st.markdown("""
<style>
  [data-testid="stMetricValue"] { font-size: 1.6rem !important; font-weight: 700; }
  [data-testid="stMetricLabel"] { font-size: 0.78rem !important; color: #aaa; }
  .kpi-card {
    background: #1A1F2E; border-radius: 12px; padding: 18px 16px;
    text-align: center; border-top: 3px solid var(--c);
  }
  .kpi-card .label { color: #aaa; font-size: 0.75rem; letter-spacing:.06em; text-transform:uppercase; }
  .kpi-card .value { font-size: 1.9rem; font-weight: 800; color: var(--c); margin: 4px 0; }
  .kpi-card .sub   { color: #888; font-size: 0.78rem; }
  .signal-badge {
    display:inline-block; padding:2px 10px; border-radius:20px;
    font-size:.8rem; font-weight:700; letter-spacing:.04em;
  }
  .sig-buy  { background:#1a3a1a; color:#1DB954; }
  .sig-sell { background:#3a1a1a; color:#FF4B4B; }
  .sig-hold { background:#3a2a00; color:#FFA500; }
  div[data-testid="stHorizontalBlock"] > div { gap: 0.6rem; }
</style>
""", unsafe_allow_html=True)

COLORS = {"BUY": "#1DB954", "SELL": "#FF4B4B", "HOLD": "#FFA500",
          "ema20": "#FFA500", "ema50": "#4FC3F7", "ema200": "#CE93D8"}

PLOT_LAYOUT = dict(
    paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
    margin=dict(l=0, r=0, t=30, b=0), font=dict(color="#FAFAFA"),
    legend=dict(bgcolor="rgba(0,0,0,0)", font_color="#ccc"),
)

# ── Sidebar ────────────────────────────────────────────────────────────────────
PAGES = ["📊 Market Overview", "🎯 Today's Signals",
         "🔍 Stock Explorer", "⚡ Screener", "📈 Backtest"]
page = st.sidebar.radio("Navigation", PAGES, label_visibility="collapsed")
st.sidebar.markdown("---")
st.sidebar.caption("NSE data via yfinance · Refreshed daily\nNot financial advice")


# ── Shared cached loaders ──────────────────────────────────────────────────────
@st.cache_data(ttl=3600)
def get_universe(index="nifty500"):
    return load_universe(index)

@st.cache_data(ttl=3600)
def get_signals():
    try:
        return load_latest_signals()
    except FileNotFoundError:
        return pd.DataFrame()

@st.cache_data(ttl=3600)
def get_stock_data(yf_symbol: str, years: int = 3):
    df = load_symbol(yf_symbol)
    cutoff = pd.Timestamp.today() - pd.DateOffset(years=years)
    df = df[df["date"] >= cutoff].reset_index(drop=True)
    df["date"] = pd.to_datetime(df["date"])
    return add_all_indicators(df)

@st.cache_data(ttl=3600)
def get_nifty50():
    try:
        df = load_symbol("^NSEI")
    except FileNotFoundError:
        from src.data.downloader import download_historical
        download_historical(["^NSEI"], show_progress=False)
        df = load_symbol("^NSEI")
    df["date"] = pd.to_datetime(df["date"])
    return df

@st.cache_data(ttl=3600)
def run_backtest_cached(yf_symbol: str, initial_capital: int):
    return get_equity_curves(yf_symbol, initial_capital=initial_capital)


# ── Chart helpers ──────────────────────────────────────────────────────────────
def kpi(col, label, value, sub=None, color="#1DB954"):
    sub_html = f'<div class="sub">{sub}</div>' if sub is not None else ""
    col.markdown(
        f'<div class="kpi-card" style="--c:{color}">'
        f'<div class="label">{label}</div>'
        f'<div class="value">{value}</div>'
        f'{sub_html}'
        f'</div>', unsafe_allow_html=True
    )

def badge(signal):
    cls = {"BUY":"sig-buy","SELL":"sig-sell","HOLD":"sig-hold"}.get(signal,"sig-hold")
    return f'<span class="signal-badge {cls}">{signal}</span>'

def sparkline_fig(series, color="#1DB954", height=60):
    fig = go.Figure(go.Scatter(
        x=series.index, y=series.values, mode="lines",
        line=dict(color=color, width=1.5),
        fill="tozeroy", fillcolor=color.replace(")", ",0.1)").replace("rgb","rgba"),
    ))
    fig.update_layout(
        height=height, margin=dict(l=0,r=0,t=0,b=0),
        xaxis=dict(visible=False), yaxis=dict(visible=False),
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
    )
    return fig

def apply_dark_layout(fig, height=400, title=None, **kwargs):
    layout = {**PLOT_LAYOUT, **kwargs}  # kwargs override PLOT_LAYOUT defaults
    fig.update_layout(height=height, title=title, **layout)
    return fig


# ══════════════════════════════════════════════════════════════════════════════
# PAGE 1 — MARKET OVERVIEW
# ══════════════════════════════════════════════════════════════════════════════
if page == "📊 Market Overview":
    st.title("📊 Market Overview")

    signals_df = get_signals()
    nifty      = get_nifty50()
    latest     = nifty.iloc[-1]
    prev       = nifty.iloc[-2]
    chg        = (latest["close"] - prev["close"]) / prev["close"] * 100
    chg_color  = COLORS["BUY"] if chg >= 0 else COLORS["SELL"]

    n_buy  = len(signals_df[signals_df["signal"] == "BUY"])  if not signals_df.empty else 0
    n_sell = len(signals_df[signals_df["signal"] == "SELL"]) if not signals_df.empty else 0
    n_hold = len(signals_df[signals_df["signal"] == "HOLD"]) if not signals_df.empty else 0
    breadth = round(len(signals_df[signals_df["ema_trend"]=="ABOVE"]) / max(len(signals_df),1)*100,1) if not signals_df.empty else 0
    breadth_color = COLORS["BUY"] if breadth > 50 else COLORS["SELL"]

    # KPI row
    c1,c2,c3,c4,c5 = st.columns(5)
    kpi(c1, "Nifty 50", f"₹{latest['close']:,.0f}", f"{chg:+.2f}% today", chg_color)
    kpi(c2, "BUY Signals",  str(n_buy),  "stocks to watch", COLORS["BUY"])
    kpi(c3, "SELL Signals", str(n_sell), "stocks to avoid", COLORS["SELL"])
    kpi(c4, "HOLD",         str(n_hold), "no clear edge",   COLORS["HOLD"])
    kpi(c5, "Market Breadth", f"{breadth}%", "above EMA 200", breadth_color)

    st.markdown("<br>", unsafe_allow_html=True)

    # Row 2: Nifty chart + signal donut
    col_chart, col_pie = st.columns([3, 1])

    with col_chart:
        st.subheader("Nifty 50 — 1 Year")
        n1y = nifty[nifty["date"] >= pd.Timestamp.today() - pd.DateOffset(years=1)].copy()
        n1y_ind = add_all_indicators(n1y)
        fig = go.Figure()
        fill_color = "rgba(29,185,84,0.15)" if chg >= 0 else "rgba(255,75,75,0.15)"
        fig.add_trace(go.Scatter(
            x=n1y["date"], y=n1y["close"], name="Nifty 50",
            line=dict(color=chg_color, width=2),
            fill="tozeroy", fillcolor=fill_color,
        ))
        for col_name, color, label in [("ema_20","#FFA500","EMA 20"),("ema_50","#4FC3F7","EMA 50")]:
            if col_name in n1y_ind.columns:
                fig.add_trace(go.Scatter(
                    x=n1y_ind["date"], y=n1y_ind[col_name],
                    name=label, line=dict(color=color, width=1.2, dash="dot"),
                ))
        apply_dark_layout(fig, height=320,
            xaxis=dict(showgrid=False, rangeslider_visible=False),
            yaxis=dict(showgrid=True, gridcolor="#1e2030"),
        )
        st.plotly_chart(fig, use_container_width=True)

    with col_pie:
        st.subheader("Signal Mix")
        if not signals_df.empty:
            counts = signals_df["signal"].value_counts().reindex(["BUY","SELL","HOLD"]).fillna(0)
            fig2 = go.Figure(go.Pie(
                labels=counts.index, values=counts.values,
                hole=0.65, textinfo="label+percent",
                marker_colors=[COLORS["BUY"], COLORS["SELL"], COLORS["HOLD"]],
                textfont_size=12,
            ))
            fig2.add_annotation(text=f"<b>{len(signals_df)}</b><br>stocks",
                x=0.5, y=0.5, showarrow=False, font=dict(size=14, color="#fff"))
            apply_dark_layout(fig2, height=320,
                showlegend=False, margin=dict(l=10,r=10,t=30,b=10))
            st.plotly_chart(fig2, use_container_width=True)

    st.markdown("---")

    # Row 3: Sector treemap
    st.subheader("Sector Signal Heatmap")
    if not signals_df.empty:
        sector_agg = (
            signals_df.groupby("sector").agg(
                avg_score=("score","mean"),
                count=("symbol","count"),
                buy=("signal", lambda x: (x=="BUY").sum()),
                sell=("signal", lambda x: (x=="SELL").sum()),
            ).reset_index()
        )
        sector_agg["label"] = sector_agg.apply(
            lambda r: f"{r['sector']}<br>Score: {r['avg_score']:.0f} | {r['buy']}B/{r['sell']}S", axis=1
        )
        fig3 = px.treemap(
            sector_agg, path=["sector"], values="count",
            color="avg_score",
            color_continuous_scale=[[0,"#FF4B4B"],[0.5,"#2a2a3a"],[1,"#1DB954"]],
            color_continuous_midpoint=0,
            custom_data=["avg_score","buy","sell"],
        )
        fig3.update_traces(
            texttemplate="<b>%{label}</b><br>Score: %{customdata[0]:.0f}",
            textfont_size=13,
        )
        fig3.update_layout(
            height=420, margin=dict(l=0,r=0,t=10,b=0),
            paper_bgcolor="rgba(0,0,0,0)",
            coloraxis_showscale=False,
        )
        st.plotly_chart(fig3, use_container_width=True)

    st.markdown("---")

    # Row 4: Top BUY and SELL tables
    col_buy, col_sell = st.columns([3, 2])

    with col_buy:
        st.subheader("🟢 Top BUY Candidates")
        if not signals_df.empty:
            buys = signals_df[signals_df["signal"]=="BUY"].head(12)[[
                "symbol","company","sector","close","score","confidence",
                "entry","stop_loss","target","rr_ratio","rsi_14"
            ]].copy()
            buys.columns = ["Symbol","Company","Sector","Price","Score",
                            "Conf%","Entry","Stop Loss","Target","R:R","RSI"]
            st.dataframe(buys, use_container_width=True, hide_index=True,
                column_config={
                    "Conf%": st.column_config.ProgressColumn("Conf%", min_value=0, max_value=100, format="%d%%"),
                    "Score": st.column_config.NumberColumn("Score", format="%d"),
                    "Price": st.column_config.NumberColumn("Price ₹", format="₹%.2f"),
                })

    with col_sell:
        st.subheader("🔴 Stocks to Avoid")
        if not signals_df.empty:
            sells = signals_df[signals_df["signal"]=="SELL"].head(10)[[
                "symbol","company","sector","close","score","rsi_14","ema_trend"
            ]].copy()
            sells.columns = ["Symbol","Company","Sector","Price","Score","RSI","EMA Trend"]
            st.dataframe(sells, use_container_width=True, hide_index=True,
                column_config={
                    "Score": st.column_config.NumberColumn("Score", format="%d"),
                    "Price": st.column_config.NumberColumn("Price ₹", format="₹%.2f"),
                })


# ══════════════════════════════════════════════════════════════════════════════
# PAGE 2 — TODAY'S SIGNALS
# ══════════════════════════════════════════════════════════════════════════════
elif page == "🎯 Today's Signals":
    st.title("🎯 Today's Signals")

    signals_df = get_signals()
    if signals_df.empty:
        st.warning("No signals found. Run `python scripts/generate_signals.py` first.")
        st.stop()

    sig_date = signals_df["date"].iloc[0]
    st.caption(f"Generated: {sig_date}  ·  {len(signals_df)} stocks analysed")

    # Filters
    col1, col2, col3 = st.columns([2, 2, 2])
    with col1:
        sectors = ["All Sectors"] + sorted(signals_df["sector"].dropna().unique().tolist())
        sector_filter = st.selectbox("Sector", sectors)
    with col2:
        min_conf = st.slider("Min Confidence", 0, 100, 40, step=5)
    with col3:
        sort_by = st.selectbox("Sort by", ["Score ↓", "RSI ↑", "R:R ↓", "52w% ↑"])

    df = signals_df.copy()
    if sector_filter != "All Sectors":
        df = df[df["sector"] == sector_filter]
    df = df[df["confidence"] >= min_conf]

    sort_map = {"Score ↓": ("score", False), "RSI ↑": ("rsi_14", True),
                "R:R ↓": ("rr_ratio", False), "52w% ↑": ("52w_pct", False)}
    sc, asc = sort_map[sort_by]
    df = df.sort_values(sc, ascending=asc).reset_index(drop=True)

    n_buy  = len(df[df["signal"]=="BUY"])
    n_sell = len(df[df["signal"]=="SELL"])
    n_hold = len(df[df["signal"]=="HOLD"])

    # Tabs
    tab_buy, tab_sell, tab_hold = st.tabs([
        f"🟢 BUY  ({n_buy})", f"🔴 SELL  ({n_sell})", f"🟡 HOLD  ({n_hold})"
    ])

    DISPLAY_COLS = ["symbol","company","sector","close","score","confidence",
                    "entry","stop_loss","target","rr_ratio","rsi_14","52w_pct","vol_ratio"]
    COL_LABELS   = ["Symbol","Company","Sector","Price ₹","Score","Conf%",
                    "Entry ₹","Stop Loss ₹","Target ₹","R:R","RSI","52w%","Vol×"]

    COL_CONFIG = {
        "Conf%":      st.column_config.ProgressColumn("Conf%", min_value=0, max_value=100, format="%d%%"),
        "Score":      st.column_config.NumberColumn("Score", format="%+d"),
        "Price ₹":    st.column_config.NumberColumn("Price ₹", format="₹%.2f"),
        "Entry ₹":    st.column_config.NumberColumn("Entry ₹", format="₹%.2f"),
        "Stop Loss ₹":st.column_config.NumberColumn("Stop Loss ₹", format="₹%.2f"),
        "Target ₹":   st.column_config.NumberColumn("Target ₹", format="₹%.2f"),
        "R:R":        st.column_config.NumberColumn("R:R", format="%.1f"),
        "RSI":        st.column_config.NumberColumn("RSI", format="%.1f"),
        "52w%":       st.column_config.NumberColumn("52w%", format="%.1f%%"),
        "Vol×":       st.column_config.NumberColumn("Vol×", format="%.1fx"),
    }

    def render_signal_tab(subset):
        if subset.empty:
            st.info("No stocks match filters.")
            return
        display = subset[DISPLAY_COLS].copy()
        display.columns = COL_LABELS
        st.dataframe(display, use_container_width=True, hide_index=True, column_config=COL_CONFIG)

    with tab_buy:
        render_signal_tab(df[df["signal"]=="BUY"])
    with tab_sell:
        render_signal_tab(df[df["signal"]=="SELL"])
    with tab_hold:
        render_signal_tab(df[df["signal"]=="HOLD"])

    # Detail card
    st.markdown("---")
    st.subheader("📋 Trade Setup Detail")
    all_syms = df["symbol"].tolist()
    if all_syms:
        selected = st.selectbox("Pick a stock", all_syms)
        row = df[df["symbol"]==selected].iloc[0]
        sig_color = COLORS.get(row["signal"], "#888")

        c1,c2,c3 = st.columns([1,1,2])
        with c1:
            st.markdown(f'<div class="kpi-card" style="--c:{sig_color}">'
                f'<div class="label">Signal</div>'
                f'<div class="value">{row["signal"]}</div>'
                f'<div class="sub">Score {row["score"]} · {row["confidence"]}% confident</div>'
                f'</div>', unsafe_allow_html=True)
        with c2:
            st.markdown(f'<div class="kpi-card" style="--c:#4FC3F7">'
                f'<div class="label">{row["company"]}</div>'
                f'<div class="value">₹{row["close"]:,.2f}</div>'
                f'<div class="sub">RSI {row["rsi_14"]} · 52w {row["52w_pct"]}%</div>'
                f'</div>', unsafe_allow_html=True)
        with c3:
            st.markdown(f"""
            <div style="background:#1A1F2E;border-radius:12px;padding:18px">
              <div style="display:flex;justify-content:space-between;margin-bottom:8px">
                <div><span style="color:#aaa;font-size:.75rem">ENTRY</span><br>
                     <b style="color:#fff;font-size:1.1rem">₹{row['entry']}</b></div>
                <div><span style="color:#aaa;font-size:.75rem">STOP LOSS</span><br>
                     <b style="color:{COLORS['SELL']};font-size:1.1rem">₹{row['stop_loss']}</b>
                     <span style="color:#888;font-size:.75rem"> -{row['risk_pct']}%</span></div>
                <div><span style="color:#aaa;font-size:.75rem">TARGET</span><br>
                     <b style="color:{COLORS['BUY']};font-size:1.1rem">₹{row['target']}</b>
                     <span style="color:#888;font-size:.75rem"> +{row['reward_pct']}%</span></div>
                <div><span style="color:#aaa;font-size:.75rem">R:R RATIO</span><br>
                     <b style="color:{COLORS['HOLD']};font-size:1.1rem">{row['rr_ratio']}</b></div>
              </div>
            </div>""", unsafe_allow_html=True)

        st.markdown("**Why this signal:**")
        for reason in str(row["reasons"]).split(" | "):
            icon = "🟢" if any(w in reason for w in ["above","bullish","oversold","breakout","positive"]) else "🔴"
            st.markdown(f"{icon} {reason}")


# ══════════════════════════════════════════════════════════════════════════════
# PAGE 3 — STOCK EXPLORER
# ══════════════════════════════════════════════════════════════════════════════
elif page == "🔍 Stock Explorer":
    st.title("🔍 Stock Explorer")

    universe = get_universe("nifty500")
    sym_map  = dict(zip(universe["symbol"], universe["yf_symbol"]))

    col1, col2 = st.columns([3, 1])
    with col1:
        selected_sym = st.selectbox("Stock", sorted(sym_map.keys()))
    with col2:
        years = st.selectbox("History", [1, 2, 3, 5], index=1)

    yf_sym = sym_map[selected_sym]
    df     = get_stock_data(yf_sym, years)

    if df.empty:
        st.error("No data.")
        st.stop()

    latest     = df.iloc[-1]
    prev_close = df.iloc[-2]["close"]
    chg        = (latest["close"] - prev_close) / prev_close * 100
    chg_color  = COLORS["BUY"] if chg >= 0 else COLORS["SELL"]

    # KPI row
    c1,c2,c3,c4,c5 = st.columns(5)
    kpi(c1, "Price",     f"₹{latest['close']:,.2f}", f"{chg:+.2f}% today", chg_color)
    kpi(c2, "RSI (14)",  f"{latest['rsi_14']:.1f}",
        "Oversold" if latest['rsi_14']<35 else ("Overbought" if latest['rsi_14']>70 else "Neutral"),
        COLORS["SELL"] if latest['rsi_14']>70 else (COLORS["BUY"] if latest['rsi_14']<35 else "#4FC3F7"))
    kpi(c3, "vs EMA 200", "ABOVE" if latest['close']>latest['ema_200'] else "BELOW",
        f"EMA200 ₹{latest['ema_200']:,.0f}",
        COLORS["BUY"] if latest['close']>latest['ema_200'] else COLORS["SELL"])
    kpi(c4, "52w Position", f"{latest['52w_pct']*100:.1f}%",
        f"L ₹{latest['52w_low']:,.0f} → H ₹{latest['52w_high']:,.0f}", "#CE93D8")
    kpi(c5, "Volume", f"{latest['vol_ratio']:.1f}×",
        "above avg" if latest['vol_ratio']>1 else "below avg",
        COLORS["BUY"] if latest['vol_ratio']>1.5 else "#4FC3F7")

    # Signal banner
    signals_df = get_signals()
    if not signals_df.empty:
        sig_row = signals_df[signals_df["symbol"] == selected_sym]
        if not sig_row.empty:
            r = sig_row.iloc[0]
            sc = COLORS.get(r["signal"],"#888")
            st.markdown(f"""
            <div style="background:#1A1F2E;border-radius:10px;padding:12px 20px;
                        border-left:4px solid {sc};margin:12px 0;display:flex;
                        align-items:center;gap:20px;flex-wrap:wrap">
              <span style="color:{sc};font-size:1.3rem;font-weight:800">{r['signal']}</span>
              <span style="color:#ccc">Score <b>{r['score']}</b> · Confidence <b>{r['confidence']}%</b></span>
              <span style="color:#aaa">Entry <b style="color:#fff">₹{r['entry']}</b></span>
              <span style="color:{COLORS['SELL']}">SL ₹{r['stop_loss']} (-{r['risk_pct']}%)</span>
              <span style="color:{COLORS['BUY']}">Target ₹{r['target']} (+{r['reward_pct']}%)</span>
              <span style="color:{COLORS['HOLD']}">R:R {r['rr_ratio']}</span>
            </div>""", unsafe_allow_html=True)

    st.markdown("<br>", unsafe_allow_html=True)

    # Tabs: Chart | Stats
    tab_chart, tab_stats = st.tabs(["📊 Chart", "📋 Key Stats"])

    with tab_chart:
        fig = make_subplots(
            rows=4, cols=1, shared_xaxes=True,
            row_heights=[0.52, 0.18, 0.15, 0.15],
            vertical_spacing=0.02,
            subplot_titles=("", "Volume", "RSI (14)", "MACD"),
        )

        # Candlestick
        fig.add_trace(go.Candlestick(
            x=df["date"], open=df["open"], high=df["high"],
            low=df["low"],  close=df["close"],
            name="OHLC",
            increasing=dict(line_color=COLORS["BUY"], fillcolor="rgba(29,185,84,0.7)"),
            decreasing=dict(line_color=COLORS["SELL"], fillcolor="rgba(255,75,75,0.7)"),
        ), row=1, col=1)

        # EMAs
        for col_name, color, label in [("ema_20","#FFA500","EMA 20"),
                                        ("ema_50","#4FC3F7","EMA 50"),
                                        ("ema_200","#CE93D8","EMA 200")]:
            fig.add_trace(go.Scatter(
                x=df["date"], y=df[col_name], name=label,
                line=dict(color=color, width=1.4),
            ), row=1, col=1)

        # Bollinger Bands
        fig.add_trace(go.Scatter(
            x=df["date"], y=df["bb_upper"], name="BB Upper",
            line=dict(color="rgba(200,200,200,0.3)", width=1), showlegend=False,
        ), row=1, col=1)
        fig.add_trace(go.Scatter(
            x=df["date"], y=df["bb_lower"], name="BB Lower",
            line=dict(color="rgba(200,200,200,0.3)", width=1),
            fill="tonexty", fillcolor="rgba(200,200,200,0.04)", showlegend=False,
        ), row=1, col=1)

        # Volume bars
        vol_colors = [COLORS["BUY"] if c >= o else COLORS["SELL"]
                      for c, o in zip(df["close"], df["open"])]
        fig.add_trace(go.Bar(
            x=df["date"], y=df["volume"], name="Volume",
            marker_color=vol_colors, opacity=0.7, showlegend=False,
        ), row=2, col=1)
        fig.add_trace(go.Scatter(
            x=df["date"], y=df["vol_ma"], name="Vol MA",
            line=dict(color="#FFA500", width=1.2), showlegend=False,
        ), row=2, col=1)

        # RSI
        fig.add_trace(go.Scatter(
            x=df["date"], y=df["rsi_14"], name="RSI",
            line=dict(color="#FFA500", width=1.5), showlegend=False,
        ), row=3, col=1)
        fig.add_hrect(y0=70, y1=100, fillcolor="rgba(255,75,75,0.08)", line_width=0, row=3, col=1)
        fig.add_hrect(y0=0,  y1=30,  fillcolor="rgba(29,185,84,0.08)", line_width=0, row=3, col=1)
        fig.add_hline(y=70, line_dash="dot", line_color=COLORS["SELL"], line_width=1, row=3, col=1)
        fig.add_hline(y=30, line_dash="dot", line_color=COLORS["BUY"],  line_width=1, row=3, col=1)

        # MACD
        macd_colors = [COLORS["BUY"] if v>=0 else COLORS["SELL"] for v in df["macd_hist"]]
        fig.add_trace(go.Bar(
            x=df["date"], y=df["macd_hist"], name="Histogram",
            marker_color=macd_colors, showlegend=False,
        ), row=4, col=1)
        fig.add_trace(go.Scatter(
            x=df["date"], y=df["macd"],        name="MACD",
            line=dict(color="#4FC3F7", width=1.3), showlegend=False,
        ), row=4, col=1)
        fig.add_trace(go.Scatter(
            x=df["date"], y=df["macd_signal"], name="Signal",
            line=dict(color="#FFA500", width=1.3), showlegend=False,
        ), row=4, col=1)

        fig.update_layout(**{**PLOT_LAYOUT,
            "height": 750, "xaxis_rangeslider_visible": False,
            "legend": dict(orientation="h", y=1.01, bgcolor="rgba(0,0,0,0)"),
        })
        for i in range(1,5):
            fig.update_xaxes(showgrid=False, row=i, col=1)
            fig.update_yaxes(gridcolor="#1e2030", row=i, col=1)
        fig.update_yaxes(range=[0, 100], row=3, col=1)

        st.plotly_chart(fig, use_container_width=True)

    with tab_stats:
        stats = {
            "Close Price": f"₹{latest['close']:,.2f}",
            "Daily Change": f"{chg:+.2f}%",
            "EMA 20":       f"₹{latest['ema_20']:,.2f}",
            "EMA 50":       f"₹{latest['ema_50']:,.2f}",
            "EMA 200":      f"₹{latest['ema_200']:,.2f}",
            "RSI (14)":     f"{latest['rsi_14']:.1f}",
            "Stoch %K":     f"{latest['stoch_k']:.1f}",
            "MACD":         f"{latest['macd']:.2f}",
            "MACD Signal":  f"{latest['macd_signal']:.2f}",
            "ATR (14)":     f"₹{latest['atr_14']:.2f}",
            "BB Upper":     f"₹{latest['bb_upper']:,.2f}",
            "BB Lower":     f"₹{latest['bb_lower']:,.2f}",
            "BB %":         f"{latest['bb_pct']*100:.1f}%",
            "52w High":     f"₹{latest['52w_high']:,.2f}",
            "52w Low":      f"₹{latest['52w_low']:,.2f}",
            "52w Position": f"{latest['52w_pct']*100:.1f}%",
            "Volume Ratio": f"{latest['vol_ratio']:.2f}×",
        }
        cols = st.columns(3)
        for i, (k, v) in enumerate(stats.items()):
            cols[i % 3].metric(k, v)


# ══════════════════════════════════════════════════════════════════════════════
# PAGE 4 — SCREENER
# ══════════════════════════════════════════════════════════════════════════════
elif page == "⚡ Screener":
    st.title("⚡ Stock Screener")

    # Preset cards
    st.subheader("Choose a Strategy")
    preset_keys  = list(PRESETS.keys())
    preset_icons = ["📉","📈","📊","🚀","⚡","↩️","💥"]
    cols = st.columns(4)
    selected_preset = st.session_state.get("preset", preset_keys[0])

    for i, (key, icon) in enumerate(zip(preset_keys, preset_icons)):
        with cols[i % 4]:
            active = selected_preset == key
            border = f"2px solid {COLORS['BUY']}" if active else "1px solid #2a2a3a"
            if st.button(f"{icon} {key.replace('_',' ').title()}", key=f"btn_{key}",
                         use_container_width=True):
                selected_preset = key
                st.session_state["preset"] = key

    st.caption(f"**Rule:** {PRESETS[selected_preset]['desc']}")

    col1, col2 = st.columns([2, 1])
    with col1:
        index = st.radio("Universe", ["nifty50", "nifty500"], horizontal=True)
    with col2:
        run = st.button("▶  Run Screener", type="primary", use_container_width=True)

    if run:
        with st.spinner(f"Screening {index}..."):
            result = screen(preset=selected_preset, index=index)

        if result.empty:
            st.info("No stocks matched today.")
        else:
            st.success(f"✅ {len(result)} stocks matched")

            # Summary stats
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Matches", len(result))
            c2.metric("Avg RSI", f"{result['rsi_14'].mean():.1f}")
            c3.metric("Avg 52w%", f"{result['52w_pct'].mean()*100:.1f}%")
            c4.metric("Avg Vol Ratio", f"{result['vol_ratio'].mean():.2f}×")

            tab_table, tab_charts = st.tabs(["📋 Results Table", "📊 Sector Breakdown"])

            with tab_table:
                display = result[[
                    "symbol","company","sector","close","rsi_14",
                    "ema_20","ema_50","ema_200","vol_ratio","52w_pct"
                ]].copy()
                display.columns = ["Symbol","Company","Sector","Price ₹",
                                   "RSI","EMA20","EMA50","EMA200","Vol×","52w%"]
                display["52w%"] = display["52w%"] * 100  # convert 0-1 → percentage
                st.dataframe(display, use_container_width=True, hide_index=True,
                    column_config={
                        "RSI": st.column_config.ProgressColumn("RSI", min_value=0, max_value=100, format="%.1f"),
                        "Price ₹": st.column_config.NumberColumn(format="₹%.2f"),
                        "Vol×": st.column_config.NumberColumn(format="%.2f×"),
                        "52w%": st.column_config.NumberColumn(format="%.1f%%"),
                    })

            with tab_charts:
                col_sec, col_rsi = st.columns(2)
                with col_sec:
                    sec = result["sector"].value_counts().reset_index()
                    sec.columns = ["Sector","Count"]
                    fig = px.pie(sec, values="Count", names="Sector", hole=0.5,
                                 color_discrete_sequence=px.colors.qualitative.Pastel)
                    apply_dark_layout(fig, height=350, title="Sector Distribution",
                                      showlegend=True)
                    st.plotly_chart(fig, use_container_width=True)

                with col_rsi:
                    fig2 = px.histogram(result, x="rsi_14", nbins=15,
                                        color_discrete_sequence=[COLORS["BUY"]])
                    fig2.add_vline(x=30, line_dash="dot", line_color=COLORS["BUY"])
                    fig2.add_vline(x=70, line_dash="dot", line_color=COLORS["SELL"])
                    apply_dark_layout(fig2, height=350, title="RSI Distribution",
                                      xaxis_title="RSI", yaxis_title="Count",
                                      xaxis=dict(showgrid=False),
                                      yaxis=dict(gridcolor="#1e2030"))
                    st.plotly_chart(fig2, use_container_width=True)


# ══════════════════════════════════════════════════════════════════════════════
# PAGE 5 — BACKTEST
# ══════════════════════════════════════════════════════════════════════════════
elif page == "📈 Backtest":
    st.title("📈 Strategy Backtest")

    universe = get_universe("nifty500")
    sym_map  = dict(zip(universe["symbol"], universe["yf_symbol"]))

    col1, col2, col3 = st.columns([3, 1, 1])
    with col1:
        bt_sym = st.selectbox("Stock", sorted(sym_map.keys()), key="bt")
    with col2:
        capital = st.number_input("Capital ₹", value=100_000, step=10_000, min_value=10_000)
    with col3:
        st.markdown("<br>", unsafe_allow_html=True)
        run_bt = st.button("▶  Run Backtest", type="primary", use_container_width=True)

    if run_bt:
        yf_sym = sym_map[bt_sym]
        with st.spinner(f"Backtesting {bt_sym} from 2008…"):
            try:
                metrics_df, equity_curves = run_backtest_cached(yf_sym, capital)
            except ValueError as e:
                st.error(str(e))
                st.stop()

        # ── Equity curve ──────────────────────────────────────────────────────
        st.subheader("Equity Curve (2008 → Today)")
        CURVE_COLORS = {
            "Buy & Hold":    "#888888",
            "EMA Cross":     COLORS["BUY"],
            "Mean Reversion":"#4FC3F7",
            "Breakout":      COLORS["HOLD"],
        }
        fig_eq = go.Figure()
        for name, equity in equity_curves.items():
            if isinstance(equity, pd.Series) and not equity.empty:
                equity.index = pd.to_datetime(equity.index)
                fig_eq.add_trace(go.Scatter(
                    x=equity.index, y=equity.values, name=name,
                    line=dict(color=CURVE_COLORS.get(name,"#fff"), width=2),
                ))
        fig_eq.update_layout(**{**PLOT_LAYOUT,
            "height": 400, "yaxis_title": "Portfolio Value (₹)",
            "xaxis": dict(showgrid=False), "yaxis": dict(gridcolor="#1e2030"),
            "legend": dict(orientation="h", y=1.02),
        })
        st.plotly_chart(fig_eq, use_container_width=True)

        # ── CAGR bar chart vs buy-and-hold ────────────────────────────────────
        bh_cagr = float(metrics_df[metrics_df["strategy"]=="Buy & Hold"]["cagr"].values[0])
        strat_df = metrics_df[metrics_df["strategy"]!="Buy & Hold"].copy()

        tab_cagr, tab_metrics, tab_trades = st.tabs(["📊 CAGR Comparison","📋 Full Metrics","🔢 Trade Stats"])

        with tab_cagr:
            fig_bar = go.Figure()
            bar_colors = [COLORS["BUY"] if float(v) > bh_cagr else COLORS["SELL"]
                          for v in strat_df["cagr"]]
            fig_bar.add_trace(go.Bar(
                x=strat_df["strategy"], y=strat_df["cagr"].astype(float),
                marker_color=bar_colors, text=strat_df["cagr"].astype(float).apply(lambda v:f"{v:.1f}%"),
                textposition="outside",
            ))
            fig_bar.add_hline(
                y=bh_cagr, line_dash="dash", line_color="#888",
                annotation_text=f"Buy & Hold {bh_cagr}%",
                annotation_position="right",
            )
            fig_bar.update_layout(**{**PLOT_LAYOUT,
                "height": 350, "yaxis_title": "CAGR (%)",
                "xaxis": dict(showgrid=False), "yaxis": dict(gridcolor="#1e2030"),
            })
            st.plotly_chart(fig_bar, use_container_width=True)

        with tab_metrics:
            display_m = metrics_df.copy()
            for col in ["win_rate", "profit_factor", "avg_days"]:
                display_m[col] = pd.to_numeric(display_m[col], errors="coerce")
            st.dataframe(display_m, use_container_width=True, hide_index=True,
                column_config={
                    "cagr":         st.column_config.NumberColumn("CAGR %", format="%.2f%%"),
                    "sharpe":       st.column_config.NumberColumn("Sharpe", format="%.3f"),
                    "max_dd":       st.column_config.NumberColumn("Max DD %", format="%.2f%%"),
                    "total_return": st.column_config.NumberColumn("Total Return %", format="%.2f%%"),
                    "win_rate":     st.column_config.NumberColumn("Win Rate %", format="%.1f%%"),
                    "profit_factor":st.column_config.NumberColumn("Profit Factor", format="%.2f"),
                    "avg_days":     st.column_config.NumberColumn("Avg Days", format="%.0f"),
                })

        with tab_trades:
            trade_df = strat_df[["strategy","trades","win_rate","avg_days","profit_factor"]].copy()
            trade_df.columns = ["Strategy","# Trades","Win Rate %","Avg Days Held","Profit Factor"]
            st.dataframe(trade_df, use_container_width=True, hide_index=True)

            # Best strategy callout
            best_idx  = strat_df["cagr"].astype(float).idxmax()
            best      = strat_df.loc[best_idx]
            best_color= COLORS["BUY"] if float(best["cagr"]) > bh_cagr else COLORS["SELL"]
            st.markdown(
                f'<div class="kpi-card" style="--c:{best_color};margin-top:12px">'
                f'<div class="label">Best Strategy for {bt_sym}</div>'
                f'<div class="value">{best["strategy"]}</div>'
                f'<div class="sub">CAGR {best["cagr"]}% · Sharpe {best["sharpe"]} · '
                f'Win Rate {best["win_rate"]}% · Max DD {best["max_dd"]}%</div>'
                f'</div>', unsafe_allow_html=True
            )
