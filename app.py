import streamlit as st
import yfinance as yf
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots

st.set_page_config(
    page_title="Stage Analysis Dashboard",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded",
)

# --- Sidebar Configuration ---
st.sidebar.header("⚙️ Chart & Strategy Settings")
ticker = st.sidebar.text_input("Target Ticker (Yahoo Format)", value="0700.HK").strip().upper()
benchmark = st.sidebar.text_input("RS Benchmark Ticker", value="2800.HK").strip().upper()
period = st.sidebar.selectbox("Historical Lookback", options=["2y", "3y", "5y", "10y"], index=2)

st.sidebar.subheader("Moving Averages & Slope")
slope_lookback = st.sidebar.slider("30W/40W Slope Lookback (Weeks)", 2, 8, 4)
atr_len = st.sidebar.slider("ATR Period (Weeks)", 5, 20, 10)
atr_ext_warn = st.sidebar.slider("ATR Extension Warning (x ATR)", 1.5, 5.0, 3.0, 0.5)
pb_weeks = st.sidebar.slider("Pullback Lookback (Weeks)", 2, 6, 3)

st.sidebar.subheader("Watchlist Screener")
default_watchlist = "0700.HK, 9988.HK, 3690.HK, 1211.HK, 1810.HK, 0981.HK, 2318.HK, 0388.HK"
watchlist_input = st.sidebar.text_area("Tickers (comma-separated)", value=default_watchlist, height=90)


@st.cache_data(ttl=900)
def fetch_weekly_data(symbol: str, lookback: str) -> pd.DataFrame:
    df = yf.download(symbol, period=lookback, interval="1wk", auto_adjust=True, progress=False)
    if df.empty:
        return df
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    df = df.dropna(subset=["Close"]).copy()
    return df


def analyze_stages(df: pd.DataFrame, bench_df: pd.DataFrame) -> pd.DataFrame:
    data = df.copy()

    # Moving Averages
    data["MA10"] = data["Close"].rolling(10).mean()
    data["MA20"] = data["Close"].rolling(20).mean()
    data["MA30"] = data["Close"].rolling(30).mean()
    data["MA40"] = data["Close"].rolling(40).mean()
    data["VolMA20"] = data["Volume"].rolling(20).mean()

    # ATR & Extension from 10W MA
    high_low = data["High"] - data["Low"]
    high_close = (data["High"] - data["Close"].shift(1)).abs()
    low_close = (data["Low"] - data["Close"].shift(1)).abs()
    tr = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
    data["ATR"] = tr.rolling(atr_len).mean()
    data["ATR_Ext"] = (data["Close"] - data["MA10"]) / data["ATR"]

    # Slopes
    ma30_slope = data["MA30"] - data["MA30"].shift(slope_lookback)
    ma40_slope = data["MA40"] - data["MA40"].shift(slope_lookback)

    above_long = (data["Close"] > data["MA30"]) & (data["Close"] > data["MA40"])
    below_long = (data["Close"] < data["MA30"]) & (data["Close"] < data["MA40"])

    is_s2 = above_long & (ma30_slope > 0) & (ma40_slope >= 0) & (data["MA10"] > data["MA20"])
    is_s4 = below_long & (ma30_slope < 0) & (ma40_slope <= 0)

    stages = []
    prev_trend = 0
    for s2, s4 in zip(is_s2, is_s4):
        if s2:
            prev_trend = 2
            stages.append(2)
        elif s4:
            prev_trend = 4
            stages.append(4)
        else:
            stages.append(3 if prev_trend == 2 else 1)
    data["Stage"] = stages

    # Signals
    high_vol = data["Volume"] > (data["VolMA20"] * 1.5)
    data["S2_Breakout"] = (data["Stage"] == 2) & (data["Stage"].shift(1) != 2) & high_vol

    recent_peak = data["High"].rolling(pb_weeks + 2).max()
    recent_low = data["Low"].rolling(pb_weeks).min()
    had_pb = (data["High"] < recent_peak) & (data["Low"] <= recent_low)
    touched_10w = (data["Low"] <= data["MA10"] + 0.5 * data["ATR"]) & (data["Low"] >= data["MA20"])
    held_support = (data["Close"] >= data["MA10"]) & (data["Close"] >= (data["High"] + data["Low"]) / 2)
    ctrl_vol = data["Volume"] < (data["VolMA20"] * 1.8)
    raw_pb = (data["Stage"] == 2) & had_pb & touched_10w & held_support & ctrl_vol & (~data["S2_Breakout"])
    data["PB_10W"] = raw_pb & (~raw_pb.shift(1, fill_value=False))

    # High-Volume Reversal Warning
    bearish_rev = (data["Close"] < data["Open"]) & (data["Close"] < (data["High"] + data["Low"]) / 2)
    peak_vol_12w = data["Volume"].rolling(12).max()
    data["HVE_Warn"] = data["Stage"].isin([2, 3]) & (data["Volume"] >= peak_vol_12w) & bearish_rev & high_vol

    # Relative Strength vs Benchmark
    if not bench_df.empty:
        aligned_bench = bench_df["Close"].reindex(data.index, method="ffill")
        rs_raw = data["Close"] / aligned_bench
        first_valid = rs_raw.dropna().iloc[0] if not rs_raw.dropna().empty else np.nan
        data["RS_Index"] = (rs_raw / first_valid) * 100.0 if pd.notna(first_valid) else np.nan
        data["RS_Fast"] = data["RS_Index"].rolling(8).mean()
        data["RS_Slow"] = data["RS_Index"].rolling(21).mean()
    else:
        data["RS_Index"] = np.nan
        data["RS_Fast"] = np.nan
        data["RS_Slow"] = np.nan

    return data


# --- Main App Layout ---
st.title("📈 Stage Analysis & Relative Strength Dashboard")
st.caption(f"Weekly Trend Framework • Benchmark: **{benchmark}**")

df_main = fetch_weekly_data(ticker, period)
df_bench = fetch_weekly_data(benchmark, period)

if df_main.empty:
    st.error(f"Could not fetch data for **{ticker}**. Check the Yahoo Finance ticker format (e.g., `0700.HK`, `AAPL`).")
    st.stop()

analyzed = analyze_stages(df_main, df_bench)
latest = analyzed.iloc[-1]

stage_names = {
    1: "Stage 1 (Basing)",
    2: "Stage 2 (Uptrend)",
    3: "Stage 3 (Topping)",
    4: "Stage 4 (Downtrend)",
}

# --- Top KPI Cards ---
col1, col2, col3, col4, col5 = st.columns(5)
col1.metric("Last Close", f"{latest['Close']:.2f}")
col2.metric("Current Stage", stage_names[int(latest["Stage"])])
ma_align = "Bullish (10 > 20)" if latest["MA10"] > latest["MA20"] else "Bearish (10 < 20)"
col3.metric("10W / 20W Alignment", ma_align)
atr_ext_val = latest["ATR_Ext"]
col4.metric(
    "10W MA Extension",
    f"{atr_ext_val:+.2f}x ATR" if pd.notna(atr_ext_val) else "N/A",
    delta="Extended" if pd.notna(atr_ext_val) and atr_ext_val >= atr_ext_warn else "Normal",
    delta_color="inverse",
)
rs_bull = pd.notna(latest["RS_Index"]) and pd.notna(latest["RS_Slow"]) and (latest["RS_Index"] > latest["RS_Slow"])
col5.metric(f"RS vs {benchmark}", "Outperforming" if rs_bull else "Underperforming")

# --- Interactive Plotly Chart ---
fig = make_subplots(
    rows=3,
    cols=1,
    shared_xaxes=True,
    vertical_spacing=0.03,
    row_heights=[0.62, 0.16, 0.22],
    subplot_titles=(f"{ticker} Weekly Price & Stage Overlay", "Weekly Volume", f"Relative Strength vs {benchmark} (Indexed = 100)"),
)

# Stage Background Shading
stage_colors = {
    1: "rgba(150, 150, 150, 0.10)",
    2: "rgba(0, 200, 83, 0.14)",
    3: "rgba(255, 152, 0, 0.14)",
    4: "rgba(244, 67, 54, 0.14)",
}

stage_series = analyzed["Stage"]
change_idx = stage_series[stage_series != stage_series.shift(1)].index.tolist()
change_idx.append(analyzed.index[-1])

for i in range(len(change_idx) - 1):
    start_dt = change_idx[i]
    end_dt = change_idx[i + 1]
    st_val = int(analyzed.loc[start_dt, "Stage"])
    fig.add_vrect(
        x0=start_dt,
        x1=end_dt,
        fillcolor=stage_colors[st_val],
        layer="below",
        line_width=0,
        row=1,
        col=1,
    )

# Candlesticks & Moving Averages
fig.add_trace(
    go.Candlestick(
        x=analyzed.index,
        open=analyzed["Open"],
        high=analyzed["High"],
        low=analyzed["Low"],
        close=analyzed["Close"],
        name="Price",
    ),
    row=1,
    col=1,
)

fig.add_trace(go.Scatter(x=analyzed.index, y=analyzed["MA10"], name="10W MA", line=dict(color="#00E5FF", width=1.2)), row=1, col=1)
fig.add_trace(go.Scatter(x=analyzed.index, y=analyzed["MA20"], name="20W MA", line=dict(color="#FFD600", width=1.2)), row=1, col=1)
fig.add_trace(go.Scatter(x=analyzed.index, y=analyzed["MA30"], name="30W MA", line=dict(color="#E040FB", width=2.2)), row=1, col=1)
fig.add_trace(go.Scatter(x=analyzed.index, y=analyzed["MA40"], name="40W MA", line=dict(color="#FFFFFF", width=2.2)), row=1, col=1)

# Signal Markers
s2_df = analyzed[analyzed["S2_Breakout"]]
pb_df = analyzed[analyzed["PB_10W"]]
hve_df = analyzed[analyzed["HVE_Warn"]]

fig.add_trace(
    go.Scatter(
        x=s2_df.index,
        y=s2_df["Low"] * 0.96,
        mode="markers+text",
        text=["S2 BO"] * len(s2_df),
        textposition="bottom center",
        marker=dict(symbol="triangle-up", size=11, color="#00E676"),
        name="S2 Breakout",
    ),
    row=1,
    col=1,
)

fig.add_trace(
    go.Scatter(
        x=pb_df.index,
        y=pb_df["Low"] * 0.97,
        mode="markers+text",
        text=["10W PB"] * len(pb_df),
        textposition="bottom center",
        marker=dict(symbol="circle", size=9, color="#00E5FF"),
        name="10W Pullback",
    ),
    row=1,
    col=1,
)

fig.add_trace(
    go.Scatter(
        x=hve_df.index,
        y=hve_df["High"] * 1.03,
        mode="markers+text",
        text=["HVE Rev"] * len(hve_df),
        textposition="top center",
        marker=dict(symbol="triangle-down", size=11, color="#FF9100"),
        name="HVE Reversal",
    ),
    row=1,
    col=1,
)

# Volume Subplot
vol_colors = ["#00C853" if c >= o else "#FF5252" for c, o in zip(analyzed["Close"], analyzed["Open"])]
fig.add_trace(go.Bar(x=analyzed.index, y=analyzed["Volume"], marker_color=vol_colors, name="Volume", showlegend=False), row=2, col=1)
fig.add_trace(go.Scatter(x=analyzed.index, y=analyzed["VolMA20"], name="20W Vol MA", line=dict(color="#FFD600", width=1)), row=2, col=1)

# RS Subplot
fig.add_trace(go.Scatter(x=analyzed.index, y=analyzed["RS_Index"], name=f"RS ({ticker}/{benchmark})", line=dict(color="#00E5FF", width=2)), row=3, col=1)
fig.add_trace(go.Scatter(x=analyzed.index, y=analyzed["RS_Fast"], name="RS 8W MA", line=dict(color="#FFD600", width=1.2)), row=3, col=1)
fig.add_trace(go.Scatter(x=analyzed.index, y=analyzed["RS_Slow"], name="RS 21W MA", line=dict(color="#E040FB", width=1.8)), row=3, col=1)

fig.update_layout(
    template="plotly_dark",
    height=850,
    xaxis_rangeslider_visible=False,
    hovermode="x unified",
    legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="right", x=1),
    margin=dict(l=20, r=20, t=50, b=20),
)

st.plotly_chart(fig, use_container_width=True)

# --- Watchlist Screener Section ---
st.subheader(f"🔍 Weekly Stage Watchlist Screener (vs {benchmark})")
tickers_list = [t.strip().upper() for t in watchlist_input.split(",") if t.strip()]

if tickers_list:
    rows = []
    for sym in tickers_list:
        w_df = fetch_weekly_data(sym, "2y")
        if w_df.empty or len(w_df) < 42:
            continue
        res = analyze_stages(w_df, df_bench)
        last_row = res.iloc[-1]
        st_num = int(last_row["Stage"])
        rs_status = (
            "Bullish"
            if (pd.notna(last_row["RS_Index"]) and pd.notna(last_row["RS_Slow"]) and last_row["RS_Index"] > last_row["RS_Slow"])
            else "Weak"
        )
        rows.append(
            {
                "Ticker": sym,
                "Close": round(float(last_row["Close"]), 2),
                "Stage": stage_names[st_num],
                "10W > 20W": "✅" if last_row["MA10"] > last_row["MA20"] else "❌",
                "10W ATR Ext": round(float(last_row["ATR_Ext"]), 2) if pd.notna(last_row["ATR_Ext"]) else None,
                f"RS vs {benchmark}": rs_status,
                "10W Pullback Signal": "🔵 YES" if bool(last_row["PB_10W"]) else "-",
                "S2 Breakout Signal": "🟢 YES" if bool(last_row["S2_Breakout"]) else "-",
            }
        )

    if rows:
        screener_df = pd.DataFrame(rows)
        st.dataframe(screener_df, use_container_width=True, hide_index=True)
    else:
        st.info("No valid watchlist data returned. Check ticker symbols.")
