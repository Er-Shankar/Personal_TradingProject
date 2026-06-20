"""
Indian Stock Trading Dashboard
Run: streamlit run src/dashboard/app.py
"""

import sys
from pathlib import Path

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
from src.backtest.runner import backtest_single_stock

# ── Page config ────────────────────────────────────────────────────────────────
st.set_page_config(
    page_title="India Trading Dashboard",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ── Sidebar navigation ─────────────────────────────────────────────────────────
PAGES = ["📊 Market Overview", "🎯 Today's Signals", "🔍 Stock Explorer", "⚡ Screener", "📈 Backtest"]
page = st.sidebar.radio("Navigation", PAGES, label_visibility="collapsed")
st.sidebar.markdown("---")
st.sidebar.caption("Data: NSE via yfinance · Refreshed daily · Not financial advice")


# ── Shared data loaders (cached) ───────────────────────────────────────────────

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
    return add_all_indicators(df)

@st.cache_data(ttl=3600)
def get_nifty50():
    try:
        df = load_symbol("^NSEI")
        df["date"] = pd.to_datetime(df["date"])
        return df
    except FileNotFoundError:
        # Download on-the-fly if not cached locally
        from src.data.downloader import download_historical
        download_historical(["^NSEI"], show_progress=False)
        df = load_symbol("^NSEI")
        df["date"] = pd.to_datetime(df["date"])
        return df


# ── Colour helpers ─────────────────────────────────────────────────────────────

def signal_color(sig):
    return {"BUY": "#1DB954", "SELL": "#FF4B4B", "HOLD": "#FFA500"}.get(sig, "#888")

def delta_color(val):
    return "normal" if val >= 0 else "inverse"


# ══════════════════════════════════════════════════════════════════════════════
# PAGE 1: Market Overview
# ══════════════════════════════════════════════════════════════════════════════

if page == "📊 Market Overview":
    st.title("📊 Market Overview")

    signals_df = get_signals()
    nifty = get_nifty50()

    # ── Row 1: KPI cards ──────────────────────────────────────────────────────
    col1, col2, col3, col4, col5 = st.columns(5)

    latest_nifty = nifty.iloc[-1]
    prev_nifty   = nifty.iloc[-2]
    nifty_chg    = (latest_nifty["close"] - prev_nifty["close"]) / prev_nifty["close"] * 100

    with col1:
        st.metric("Nifty 50", f"₹{latest_nifty['close']:,.0f}", f"{nifty_chg:+.2f}%")
    with col2:
        n_buy  = len(signals_df[signals_df["signal"] == "BUY"])  if not signals_df.empty else 0
        st.metric("BUY Signals", n_buy, delta=None)
    with col3:
        n_sell = len(signals_df[signals_df["signal"] == "SELL"]) if not signals_df.empty else 0
        st.metric("SELL Signals", n_sell, delta=None)
    with col4:
        n_hold = len(signals_df[signals_df["signal"] == "HOLD"]) if not signals_df.empty else 0
        st.metric("HOLD", n_hold, delta=None)
    with col5:
        sig_date = signals_df["date"].iloc[0] if not signals_df.empty else "—"
        st.metric("Signal Date", str(sig_date))

    st.markdown("---")

    # ── Row 2: Nifty chart + signal donut ─────────────────────────────────────
    col_chart, col_pie = st.columns([3, 1])

    with col_chart:
        st.subheader("Nifty 50 — Last 1 Year")
        nifty1y = nifty[nifty["date"] >= pd.Timestamp.today() - pd.DateOffset(years=1)]
        fig = go.Figure()
        fig.add_trace(go.Scatter(
            x=nifty1y["date"], y=nifty1y["close"],
            mode="lines", line=dict(color="#1DB954", width=2),
            fill="tozeroy", fillcolor="rgba(29,185,84,0.08)",
        ))
        fig.update_layout(
            height=300, margin=dict(l=0, r=0, t=10, b=0),
            paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
            xaxis=dict(showgrid=False), yaxis=dict(showgrid=True, gridcolor="#222"),
        )
        st.plotly_chart(fig, use_container_width=True)

    with col_pie:
        st.subheader("Signal Mix")
        if not signals_df.empty:
            counts = signals_df["signal"].value_counts()
            fig2 = go.Figure(go.Pie(
                labels=counts.index, values=counts.values,
                hole=0.6,
                marker_colors=["#1DB954", "#FF4B4B", "#FFA500"],
            ))
            fig2.update_layout(
                height=300, margin=dict(l=0, r=0, t=10, b=0),
                paper_bgcolor="rgba(0,0,0,0)",
                showlegend=True,
                legend=dict(orientation="h", y=-0.1),
            )
            st.plotly_chart(fig2, use_container_width=True)

    # ── Row 3: Sector heatmap ─────────────────────────────────────────────────
    st.subheader("Sector Signal Heatmap")
    if not signals_df.empty:
        sector_scores = (
            signals_df.groupby("sector")["score"].mean()
            .sort_values(ascending=False)
            .reset_index()
        )
        sector_scores.columns = ["Sector", "Avg Score"]
        fig3 = px.bar(
            sector_scores, x="Avg Score", y="Sector", orientation="h",
            color="Avg Score",
            color_continuous_scale=["#FF4B4B", "#888888", "#1DB954"],
            color_continuous_midpoint=0,
        )
        fig3.update_layout(
            height=450, margin=dict(l=0, r=0, t=10, b=0),
            paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
            coloraxis_showscale=False,
            yaxis=dict(autorange="reversed"),
        )
        st.plotly_chart(fig3, use_container_width=True)

    # ── Row 4: Top BUY table ──────────────────────────────────────────────────
    st.subheader("Top BUY Candidates Today")
    if not signals_df.empty:
        buys = signals_df[signals_df["signal"] == "BUY"].head(15)[
            ["symbol", "company", "sector", "close", "score", "confidence",
             "entry", "stop_loss", "target", "rr_ratio", "rsi_14", "52w_pct"]
        ].copy()
        buys.columns = ["Symbol", "Company", "Sector", "Price", "Score", "Conf%",
                         "Entry", "Stop Loss", "Target", "R:R", "RSI", "52w%"]
        st.dataframe(buys, use_container_width=True, hide_index=True)


# ══════════════════════════════════════════════════════════════════════════════
# PAGE 2: Today's Signals
# ══════════════════════════════════════════════════════════════════════════════

elif page == "🎯 Today's Signals":
    st.title("🎯 Today's Signals")
    signals_df = get_signals()

    if signals_df.empty:
        st.warning("No signals found. Run `python scripts/generate_signals.py` first.")
        st.stop()

    # Filters
    col1, col2, col3 = st.columns(3)
    with col1:
        sig_filter = st.multiselect("Signal", ["BUY", "SELL", "HOLD"], default=["BUY", "SELL"])
    with col2:
        sectors = ["All"] + sorted(signals_df["sector"].dropna().unique().tolist())
        sector_filter = st.selectbox("Sector", sectors)
    with col3:
        min_conf = st.slider("Min Confidence %", 0, 100, 50)

    df = signals_df[signals_df["signal"].isin(sig_filter)]
    if sector_filter != "All":
        df = df[df["sector"] == sector_filter]
    df = df[df["confidence"] >= min_conf]

    st.caption(f"Showing {len(df)} stocks")

    # Colour-coded table
    def highlight_signal(val):
        colors = {"BUY": "#1a3a1a", "SELL": "#3a1a1a", "HOLD": "#3a2a00"}
        return f"background-color: {colors.get(val, '')}"

    display_cols = ["symbol", "company", "sector", "close", "signal", "score",
                    "confidence", "entry", "stop_loss", "target", "rr_ratio",
                    "rsi_14", "ema_trend", "52w_pct"]
    styled = df[display_cols].style.applymap(highlight_signal, subset=["signal"])
    st.dataframe(styled, use_container_width=True, hide_index=True)

    # Detail card for selected stock
    st.markdown("---")
    st.subheader("Signal Detail")
    selected = st.selectbox("Select stock for detail", df["symbol"].tolist())
    if selected:
        row = df[df["symbol"] == selected].iloc[0]
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Signal", row["signal"])
        c2.metric("Score", row["score"])
        c3.metric("Confidence", f"{row['confidence']}%")
        c4.metric("RSI", row["rsi_14"])

        c5, c6, c7, c8 = st.columns(4)
        c5.metric("Entry", f"₹{row['entry']}")
        c6.metric("Stop Loss", f"₹{row['stop_loss']}", f"-{row['risk_pct']}%")
        c7.metric("Target", f"₹{row['target']}", f"+{row['reward_pct']}%")
        c8.metric("R:R Ratio", row["rr_ratio"])

        st.markdown("**Reasons:**")
        for reason in str(row["reasons"]).split(" | "):
            st.markdown(f"- {reason}")


# ══════════════════════════════════════════════════════════════════════════════
# PAGE 3: Stock Explorer
# ══════════════════════════════════════════════════════════════════════════════

elif page == "🔍 Stock Explorer":
    st.title("🔍 Stock Explorer")

    universe = get_universe("nifty500")
    sym_map = dict(zip(universe["symbol"], universe["yf_symbol"]))
    companies = dict(zip(universe["symbol"], universe["company_name"]))

    col1, col2 = st.columns([2, 1])
    with col1:
        selected_sym = st.selectbox("Select Stock", sorted(sym_map.keys()))
    with col2:
        years = st.selectbox("History", [1, 2, 3, 5, 10], index=2)

    yf_sym = sym_map[selected_sym]
    df = get_stock_data(yf_sym, years)

    if df.empty:
        st.error("No data available.")
        st.stop()

    latest = df.iloc[-1]

    # KPI row
    c1, c2, c3, c4, c5 = st.columns(5)
    prev_close = df.iloc[-2]["close"]
    chg = (latest["close"] - prev_close) / prev_close * 100
    c1.metric("Price", f"₹{latest['close']:,.2f}", f"{chg:+.2f}%")
    c2.metric("RSI(14)", f"{latest['rsi_14']:.1f}")
    c3.metric("EMA200", f"₹{latest['ema_200']:,.2f}")
    c4.metric("52w Position", f"{latest['52w_pct']*100:.1f}%")
    c5.metric("Vol Ratio", f"{latest['vol_ratio']:.2f}x")

    # Today's signal for this stock
    signals_df = get_signals()
    if not signals_df.empty:
        sig_row = signals_df[signals_df["symbol"] == selected_sym]
        if not sig_row.empty:
            r = sig_row.iloc[0]
            color = signal_color(r["signal"])
            st.markdown(
                f"**Signal:** <span style='color:{color};font-size:1.2em;font-weight:bold'>"
                f"{r['signal']}</span> (score {r['score']}, confidence {r['confidence']}%) &nbsp;|&nbsp; "
                f"Entry ₹{r['entry']} | SL ₹{r['stop_loss']} | Target ₹{r['target']}",
                unsafe_allow_html=True,
            )

    st.markdown("---")

    # ── Candlestick + indicators chart ────────────────────────────────────────
    fig = make_subplots(
        rows=3, cols=1, shared_xaxes=True,
        row_heights=[0.6, 0.2, 0.2],
        vertical_spacing=0.03,
    )

    # Candlestick
    fig.add_trace(go.Candlestick(
        x=df["date"], open=df["open"], high=df["high"],
        low=df["low"], close=df["close"],
        name="OHLC", increasing_line_color="#1DB954",
        decreasing_line_color="#FF4B4B",
    ), row=1, col=1)

    # EMAs
    for period, color in [(20, "#FFA500"), (50, "#4FC3F7"), (200, "#CE93D8")]:
        col_name = f"ema_{period}"
        if col_name in df.columns:
            fig.add_trace(go.Scatter(
                x=df["date"], y=df[col_name], name=f"EMA{period}",
                line=dict(color=color, width=1.2),
            ), row=1, col=1)

    # Bollinger Bands
    fig.add_trace(go.Scatter(
        x=df["date"], y=df["bb_upper"], name="BB Upper",
        line=dict(color="rgba(150,150,150,0.4)", width=1, dash="dot"),
        showlegend=False,
    ), row=1, col=1)
    fig.add_trace(go.Scatter(
        x=df["date"], y=df["bb_lower"], name="BB Lower",
        line=dict(color="rgba(150,150,150,0.4)", width=1, dash="dot"),
        fill="tonexty", fillcolor="rgba(150,150,150,0.05)",
        showlegend=False,
    ), row=1, col=1)

    # RSI
    fig.add_trace(go.Scatter(
        x=df["date"], y=df["rsi_14"], name="RSI",
        line=dict(color="#FFA500", width=1.5),
    ), row=2, col=1)
    fig.add_hline(y=70, line_dash="dot", line_color="#FF4B4B", row=2, col=1)
    fig.add_hline(y=30, line_dash="dot", line_color="#1DB954", row=2, col=1)

    # MACD
    colors_macd = ["#1DB954" if v >= 0 else "#FF4B4B" for v in df["macd_hist"]]
    fig.add_trace(go.Bar(
        x=df["date"], y=df["macd_hist"], name="MACD Hist",
        marker_color=colors_macd,
    ), row=3, col=1)
    fig.add_trace(go.Scatter(
        x=df["date"], y=df["macd"], name="MACD",
        line=dict(color="#4FC3F7", width=1.2),
    ), row=3, col=1)
    fig.add_trace(go.Scatter(
        x=df["date"], y=df["macd_signal"], name="Signal",
        line=dict(color="#FFA500", width=1.2),
    ), row=3, col=1)

    fig.update_layout(
        height=700,
        paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        xaxis_rangeslider_visible=False,
        legend=dict(orientation="h", y=1.02),
        margin=dict(l=0, r=0, t=30, b=0),
        yaxis2=dict(title="RSI", range=[0, 100]),
        yaxis3=dict(title="MACD"),
    )
    for i in range(1, 4):
        fig.update_xaxes(showgrid=False, row=i, col=1)
        fig.update_yaxes(gridcolor="#1e2030", row=i, col=1)

    st.plotly_chart(fig, use_container_width=True)


# ══════════════════════════════════════════════════════════════════════════════
# PAGE 4: Screener
# ══════════════════════════════════════════════════════════════════════════════

elif page == "⚡ Screener":
    st.title("⚡ Stock Screener")

    col1, col2 = st.columns([2, 1])
    with col1:
        preset = st.selectbox("Select Preset", list(PRESETS.keys()))
        st.caption(PRESETS[preset]["desc"])
    with col2:
        index = st.selectbox("Universe", ["nifty50", "nifty500"])

    if st.button("Run Screener", type="primary"):
        with st.spinner(f"Screening {index}..."):
            result = screen(preset=preset, index=index)

        if result.empty:
            st.info("No stocks matched the criteria today.")
        else:
            st.success(f"Found {len(result)} matching stocks")
            display = result[["symbol", "company", "sector", "close", "rsi_14",
                               "ema_20", "ema_50", "ema_200", "vol_ratio", "52w_pct"]].copy()
            display.columns = ["Symbol", "Company", "Sector", "Price", "RSI",
                                "EMA20", "EMA50", "EMA200", "Vol Ratio", "52w%"]
            st.dataframe(display, use_container_width=True, hide_index=True)

            # Sector breakdown
            st.subheader("Sector Breakdown")
            sector_counts = result["sector"].value_counts().reset_index()
            sector_counts.columns = ["Sector", "Count"]
            fig = px.bar(sector_counts, x="Count", y="Sector", orientation="h",
                         color="Count", color_continuous_scale="Greens")
            fig.update_layout(
                height=300, margin=dict(l=0, r=0, t=10, b=0),
                paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                coloraxis_showscale=False,
                yaxis=dict(autorange="reversed"),
            )
            st.plotly_chart(fig, use_container_width=True)


# ══════════════════════════════════════════════════════════════════════════════
# PAGE 5: Backtest
# ══════════════════════════════════════════════════════════════════════════════

elif page == "📈 Backtest":
    st.title("📈 Backtest Strategies")

    universe = get_universe("nifty500")
    sym_map = dict(zip(universe["symbol"], universe["yf_symbol"]))

    col1, col2 = st.columns([2, 1])
    with col1:
        bt_sym = st.selectbox("Select Stock", sorted(sym_map.keys()), key="bt_sym")
    with col2:
        capital = st.number_input("Initial Capital (₹)", value=100_000, step=10_000)

    if st.button("Run Backtest", type="primary"):
        with st.spinner("Running all strategies..."):
            result = backtest_single_stock(sym_map[bt_sym], initial_capital=capital)

        st.subheader(f"Strategy Comparison — {bt_sym}")
        st.dataframe(result, use_container_width=True, hide_index=True)

        # Bar chart comparison
        plot_df = result[result["strategy"] != "Buy & Hold"].copy()
        bh_cagr = float(result[result["strategy"] == "Buy & Hold"]["cagr"].values[0])

        fig = go.Figure()
        fig.add_trace(go.Bar(
            x=plot_df["strategy"], y=plot_df["cagr"].astype(float),
            name="Strategy CAGR",
            marker_color=["#1DB954" if v > bh_cagr else "#FF4B4B"
                          for v in plot_df["cagr"].astype(float)],
        ))
        fig.add_hline(y=bh_cagr, line_dash="dash", line_color="#FFA500",
                      annotation_text=f"Buy & Hold: {bh_cagr}%")
        fig.update_layout(
            title="CAGR vs Buy & Hold",
            yaxis_title="CAGR (%)",
            height=350,
            paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
            yaxis=dict(gridcolor="#1e2030"),
            margin=dict(l=0, r=0, t=40, b=0),
        )
        st.plotly_chart(fig, use_container_width=True)

        # Metrics cards for each strategy
        st.subheader("Detailed Metrics")
        cols = st.columns(len(result))
        for col, (_, row) in zip(cols, result.iterrows()):
            with col:
                st.markdown(f"**{row['strategy']}**")
                st.metric("CAGR", f"{row['cagr']}%")
                st.metric("Sharpe", row['sharpe'])
                st.metric("Max DD", f"{row['max_dd']}%")
                if row['strategy'] != "Buy & Hold":
                    st.metric("Win Rate", f"{row['win_rate']}%")
                    st.metric("Trades", row['trades'])
