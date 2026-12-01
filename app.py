import json
import os
from datetime import datetime
from zoneinfo import ZoneInfo
import streamlit as st
import yfinance as yf
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots

HK_TZ = ZoneInfo("Asia/Hong_Kong")

st.set_page_config(
    page_title="港股通階段分析儀表板 | Stage Analysis",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded",
)

if "last_manual_refresh" not in st.session_state:
    st.session_state["last_manual_refresh"] = None

DEFAULT_HK_CONNECT_STOCKS = {
    "0700.HK": "騰訊控股",
    "9988.HK": "阿里巴巴-W",
    "3690.HK": "美團-W",
    "1810.HK": "小米集團-W",
    "9888.HK": "百度集團-SW",
    "9618.HK": "京東集團-SW",
    "9999.HK": "網易-S",
    "1024.HK": "快手-W",
    "0981.HK": "中芯國際",
    "1211.HK": "比亞迪股份",
    "2015.HK": "理想汽車-W",
    "9868.HK": "小鵬汽車-W",
    "0175.HK": "吉利汽車",
    "2382.HK": "舜宇光學科技",
    "0340.HK": "潼關黃金",
    "1818.HK": "招金礦業",
    "1787.HK": "山東黃金",
    "2899.HK": "紫金礦業",
    "0388.HK": "香港交易所",
    "2318.HK": "中國平安",
    "0939.HK": "建設銀行",
    "1398.HK": "工商銀行",
    "0941.HK": "中國移動",
    "0883.HK": "中國海洋石油",
    "1088.HK": "中國神華",
    "1299.HK": "友邦保險",
    "0005.HK": "匯豐控股",
    "0001.HK": "長和",
    "0011.HK": "恒生銀行",
    "0016.HK": "新鴻基地產",
    "0027.HK": "銀河娛樂",
    "0066.HK": "港鐵公司",
    "0267.HK": "中信股份",
    "0288.HK": "萬洲國際",
    "0291.HK": "華潤啤酒",
    "0669.HK": "創科實業",
    "0857.HK": "中國石油股份",
    "1093.HK": "石藥集團",
    "1177.HK": "中國生物製藥",
    "1928.HK": "金沙中國有限公司",
    "2628.HK": "中國人壽",
    "3968.HK": "招商銀行",
    "2269.HK": "藥明生物",
    "1801.HK": "信達生物",
    "0013.HK": "和黃醫藥",
    "2020.HK": "安踏體育",
    "2331.HK": "李寧",
    "9633.HK": "農夫山泉",
}


def normalize_hk_ticker(raw_code: str) -> str:
    s = str(raw_code).strip().upper()
    if s.endswith(".HK"):
        s = s[:-3]
    if s.isdigit():
        return f"{int(s):04d}.HK"
    return f"{s}.HK" if s else ""


@st.cache_data(ttl=1800)
def load_full_hk_connect_map() -> dict:
    csv_path = "data/hk_connect_all.csv"
    if os.path.exists(csv_path):
        try:
            df = pd.read_csv(csv_path, dtype=str)
            loaded = {}
            for _, row in df.iterrows():
                tkr = normalize_hk_ticker(row.get("ticker", ""))
                name = str(row.get("name", "")).strip()
                if tkr:
                    loaded[tkr] = "" if name.lower() == "nan" else name
            if loaded:
                return loaded
        except Exception:
            pass
    return DEFAULT_HK_CONNECT_STOCKS.copy()


@st.cache_data(ttl=1800)
def load_precomputed_scan() -> tuple[pd.DataFrame | None, dict | None]:
    scan_csv = "data/latest_scan.csv"
    summary_json = "data/scan_summary.json"
    scan_df = pd.read_csv(scan_csv) if os.path.exists(scan_csv) else None
    summary_data = None
    if os.path.exists(summary_json):
        with open(summary_json, "r", encoding="utf-8") as f:
            summary_data = json.load(f)
    return scan_df, summary_data


hk_stock_map = load_full_hk_connect_map()
pre_scan_df, scan_summary = load_precomputed_scan()

WATCHLIST_PRESETS = {
    f"全部港股通清單 ({len(hk_stock_map)} 檔)": list(hk_stock_map.keys()),
    "港股通科技與 AI": ["0700.HK", "9988.HK", "3690.HK", "1810.HK", "9888.HK", "9618.HK", "9999.HK", "1024.HK"],
    "港股通新能源、晶片與黃金": ["0981.HK", "1211.HK", "2015.HK", "9868.HK", "0175.HK", "2382.HK", "0340.HK", "1818.HK", "1787.HK", "2899.HK"],
    "港股通金融與高息中特估": ["0388.HK", "2318.HK", "0939.HK", "1398.HK", "0941.HK", "0883.HK", "1088.HK", "1299.HK", "0005.HK", "0857.HK", "2628.HK", "3968.HK"],
    "港股通醫藥與消費": ["2269.HK", "1801.HK", "0013.HK", "2020.HK", "2331.HK", "9633.HK", "1093.HK", "1177.HK", "0291.HK", "0288.HK", "0027.HK", "1928.HK"],
}

# --- 側邊欄設定 ---
st.sidebar.header("⚙️ 圖表與港股通設定")
st.sidebar.caption("🕒 每日 **17:00 HKT** 自動抓取全市場名單並掃描")

if st.sidebar.button("🔄 清除快取並重新抓取最新資料", use_container_width=True):
    st.cache_data.clear()
    st.session_state["last_manual_refresh"] = datetime.now(HK_TZ).strftime("%Y-%m-%d %H:%M:%S HKT")
    st.rerun()

if st.session_state["last_manual_refresh"]:
    st.sidebar.success(f"已重新抓取：{st.session_state['last_manual_refresh']}")

preset_choice = st.sidebar.selectbox(
    "快速選擇港股通清單",
    options=list(WATCHLIST_PRESETS.keys()) + ["自訂輸入代號"],
    index=0,
)

if preset_choice != "自訂輸入代號":
    active_watchlist = WATCHLIST_PRESETS[preset_choice]
    quick_options = [f"{sym} ({hk_stock_map.get(sym, '')})" for sym in active_watchlist]
    selected_label = st.sidebar.selectbox("選擇主圖分析標的", options=quick_options, index=0)
    ticker = selected_label.split(" ")[0]
else:
    custom_raw = st.sidebar.text_area(
        "輸入自訂代號（逗號分隔）",
        value="0700.HK, 9988.HK, 3690.HK, 1211.HK, 1810.HK, 0981.HK",
        height=80,
    )
    active_watchlist = [normalize_hk_ticker(t) for t in custom_raw.split(",") if t.strip()]
    ticker = normalize_hk_ticker(st.sidebar.text_input("輸入主圖分析代號", value="0700.HK"))

benchmark = normalize_hk_ticker(st.sidebar.text_input("RS 相對強弱基準標的", value="2800.HK"))
period = st.sidebar.selectbox("歷史回溯區間", options=["2y", "3y", "5y", "10y"], index=2)

st.sidebar.subheader("均線與訊號參數")
slope_lookback = st.sidebar.slider("30W/40W 斜率回溯週數", 2, 8, 4)
atr_len = st.sidebar.slider("ATR 週期 (週)", 5, 20, 10)
atr_ext_warn = st.sidebar.slider("ATR 乖離延伸警示倍數", 1.5, 5.0, 3.0, 0.5)
pb_weeks = st.sidebar.slider("拉回測試回溯週數", 2, 6, 3)


@st.cache_data(ttl=1800)
def fetch_single_weekly(symbol: str, lookback: str) -> pd.DataFrame:
    df = yf.download(symbol, period=lookback, interval="1wk", auto_adjust=True, progress=False)
    if df.empty:
        return df
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    return df.dropna(subset=["Close"]).copy()


@st.cache_data(ttl=1800)
def fetch_batch_weekly(symbols: tuple, lookback: str = "2y") -> dict:
    sym_list = list(symbols)
    if not sym_list:
        return {}
    raw = yf.download(
        sym_list,
        period=lookback,
        interval="1wk",
        group_by="ticker",
        auto_adjust=True,
        threads=True,
        progress=False,
    )
    result = {}
    if raw.empty:
        return result
    if len(sym_list) == 1:
        sym = sym_list[0]
        df_one = raw.copy()
        if isinstance(df_one.columns, pd.MultiIndex):
            df_one.columns = df_one.columns.get_level_values(0)
        df_one = df_one.dropna(subset=["Close"])
        if not df_one.empty:
            result[sym] = df_one
        return result
    for sym in sym_list:
        if sym in raw.columns.get_level_values(0):
            sub = raw[sym].dropna(subset=["Close"]).copy()
            if not sub.empty:
                result[sym] = sub
    return result


def analyze_stages(df: pd.DataFrame, bench_df: pd.DataFrame) -> pd.DataFrame:
    data = df.copy()
    data["MA10"] = data["Close"].rolling(10).mean()
    data["MA20"] = data["Close"].rolling(20).mean()
    data["MA30"] = data["Close"].rolling(30).mean()
    data["MA40"] = data["Close"].rolling(40).mean()
    data["VolMA20"] = data["Volume"].rolling(20).mean()

    tr = pd.concat(
        [
            data["High"] - data["Low"],
            (data["High"] - data["Close"].shift(1)).abs(),
            (data["Low"] - data["Close"].shift(1)).abs(),
        ],
        axis=1,
    ).max(axis=1)
    data["ATR"] = tr.rolling(atr_len).mean()
    data["ATR_Ext"] = (data["Close"] - data["MA10"]) / data["ATR"]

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

    bearish_rev = (data["Close"] < data["Open"]) & (data["Close"] < (data["High"] + data["Low"]) / 2)
    peak_vol_12w = data["Volume"].rolling(12).max()
    data["HVE_Warn"] = data["Stage"].isin([2, 3]) & (data["Volume"] >= peak_vol_12w) & bearish_rev & high_vol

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


# --- 主畫面 ---
stock_name = hk_stock_map.get(ticker, "")
display_title = f"{ticker} {stock_name}".strip()
last_scan_str = scan_summary.get("updated_at_hkt", "尚未執行自動排程掃描") if scan_summary else "尚未執行自動排程掃描"

st.title("📈 港股通階段分析與相對強弱儀表板")
st.info(
    f"📢 **每日 17:00 HKT 資料更新**：排程每天香港時間 **17:00** 自動更新港股通全市場名單與掃描結果 "
    f"（目前名單共 **{len(hk_stock_map)}** 檔 • 最新全市場掃描時間：**{last_scan_str}**）。"
)
st.caption(f"週線趨勢分析框架 • 目前標的：**{display_title}** • 相對強弱基準：**{benchmark}**")

df_main = fetch_single_weekly(ticker, period)
df_bench = fetch_single_weekly(benchmark, period)

if df_main.empty:
    st.error(f"無法取得 **{ticker}** 的資料，請確認 Yahoo Finance 代號格式（例如 `0700.HK`）。")
    st.stop()

analyzed = analyze_stages(df_main, df_bench)
latest = analyzed.iloc[-1]

stage_names = {
    1: "Stage 1 (築底盤整)",
    2: "Stage 2 (上升趨勢)",
    3: "Stage 3 (頭部震盪)",
    4: "Stage 4 (下降趨勢)",
}

col1, col2, col3, col4, col5 = st.columns(5)
col1.metric("最新週線收盤", f"{latest['Close']:.2f}")
col2.metric("目前所處階段", stage_names[int(latest["Stage"])])
ma_align = "多頭排列 (10 > 20)" if latest["MA10"] > latest["MA20"] else "空頭排列 (10 < 20)"
col3.metric("10W / 20W 均線", ma_align)
atr_ext_val = latest["ATR_Ext"]
col4.metric(
    "距 10W 均線乖離",
    f"{atr_ext_val:+.2f}x ATR" if pd.notna(atr_ext_val) else "N/A",
    delta="過度延伸" if pd.notna(atr_ext_val) and atr_ext_val >= atr_ext_warn else "正常區間",
    delta_color="inverse",
)
rs_bull = pd.notna(latest["RS_Index"]) and pd.notna(latest["RS_Slow"]) and (latest["RS_Index"] > latest["RS_Slow"])
col5.metric(f"RS 強弱 (vs {benchmark})", "強於基準" if rs_bull else "弱於基準")

fig = make_subplots(
    rows=3,
    cols=1,
    shared_xaxes=True,
    vertical_spacing=0.03,
    row_heights=[0.62, 0.16, 0.22],
    subplot_titles=(
        f"{display_title} 週線價格與階段分析",
        "週成交量",
        f"相對強弱線 RS vs {benchmark} (起始基準 = 100)",
    ),
)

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

fig.add_trace(
    go.Candlestick(
        x=analyzed.index,
        open=analyzed["Open"],
        high=analyzed["High"],
        low=analyzed["Low"],
        close=analyzed["Close"],
        name="週K線",
    ),
    row=1,
    col=1,
)

fig.add_trace(go.Scatter(x=analyzed.index, y=analyzed["MA10"], name="10週線", line=dict(color="#00E5FF", width=1.2)), row=1, col=1)
fig.add_trace(go.Scatter(x=analyzed.index, y=analyzed["MA20"], name="20週線", line=dict(color="#FFD600", width=1.2)), row=1, col=1)
fig.add_trace(go.Scatter(x=analyzed.index, y=analyzed["MA30"], name="30週線", line=dict(color="#E040FB", width=2.2)), row=1, col=1)
fig.add_trace(go.Scatter(x=analyzed.index, y=analyzed["MA40"], name="40週線", line=dict(color="#FFFFFF", width=2.2)), row=1, col=1)

s2_df = analyzed[analyzed["S2_Breakout"]]
pb_df = analyzed[analyzed["PB_10W"]]
hve_df = analyzed[analyzed["HVE_Warn"]]

fig.add_trace(
    go.Scatter(
        x=s2_df.index,
        y=s2_df["Low"] * 0.96,
        mode="markers+text",
        text=["S2突破"] * len(s2_df),
        textposition="bottom center",
        marker=dict(symbol="triangle-up", size=11, color="#00E676"),
        name="S2突破",
    ),
    row=1,
    col=1,
)

fig.add_trace(
    go.Scatter(
        x=pb_df.index,
        y=pb_df["Low"] * 0.97,
        mode="markers+text",
        text=["10W拉回"] * len(pb_df),
        textposition="bottom center",
        marker=dict(symbol="circle", size=9, color="#00E5FF"),
        name="10W拉回買點",
    ),
    row=1,
    col=1,
)

fig.add_trace(
    go.Scatter(
        x=hve_df.index,
        y=hve_df["High"] * 1.03,
        mode="markers+text",
        text=["爆量反轉"] * len(hve_df),
        textposition="top center",
        marker=dict(symbol="triangle-down", size=11, color="#FF9100"),
        name="爆量反轉警訊",
    ),
    row=1,
    col=1,
)

vol_colors = ["#00C853" if c >= o else "#FF5252" for c, o in zip(analyzed["Close"], analyzed["Open"])]
fig.add_trace(go.Bar(x=analyzed.index, y=analyzed["Volume"], marker_color=vol_colors, name="成交量", showlegend=False), row=2, col=1)
fig.add_trace(go.Scatter(x=analyzed.index, y=analyzed["VolMA20"], name="20週均量", line=dict(color="#FFD600", width=1)), row=2, col=1)

fig.add_trace(go.Scatter(x=analyzed.index, y=analyzed["RS_Index"], name=f"RS ({ticker}/{benchmark})", line=dict(color="#00E5FF", width=2)), row=3, col=1)
fig.add_trace(go.Scatter(x=analyzed.index, y=analyzed["RS_Fast"], name="RS 8週均線", line=dict(color="#FFD600", width=1.2)), row=3, col=1)
fig.add_trace(go.Scatter(x=analyzed.index, y=analyzed["RS_Slow"], name="RS 21週均線", line=dict(color="#E040FB", width=1.8)), row=3, col=1)

fig.update_layout(
    template="plotly_dark",
    height=840,
    xaxis_rangeslider_visible=False,
    hovermode="x unified",
    legend=dict(orientation="h", yanchor="bottom", y=1.01, xanchor="right", x=1),
    margin=dict(l=20, r=20, t=50, b=20),
)

st.plotly_chart(fig, use_container_width=True)

# --- 港股通掃描器與訊號篩選 ---
st.divider()
st.subheader(f"🔍 港股通階段分析與訊號篩選器 (掃描範圍：{len(active_watchlist)} 檔 • 基準：{benchmark})")

fcol1, fcol2, fcol3, fcol4, fcol5 = st.columns(5)
only_stage2 = fcol1.checkbox("僅顯示 Stage 2 (上升趨勢)", value=False)
only_pb10 = fcol2.checkbox("僅顯示 10W 拉回買點", value=False)
only_s2_bo = fcol3.checkbox("僅顯示 S2 突破訊號", value=False)
only_rs_bull = fcol4.checkbox("僅顯示 RS 強於大盤", value=False)
force_live_scan = fcol5.checkbox("強制即時重算目前清單", value=False)

if active_watchlist:
    screener_df = None

    # 優先使用每日 17:00 預先掃描好的結果（除非勾選強制即時重算或未包含所選清單）
    if not force_live_scan and pre_scan_df is not None and not pre_scan_df.empty and benchmark == "2800.HK":
        sub_pre = pre_scan_df[pre_scan_df["代號"].isin(active_watchlist)].copy()
        if len(sub_pre) >= max(1, int(len(active_watchlist) * 0.7)):
            screener_df = sub_pre

    if screener_df is None:
        rows = []
        with st.spinner(f"正在批量掃描 {len(active_watchlist)} 檔港股通週線數據..."):
            batch_data = fetch_batch_weekly(tuple(active_watchlist), "2y")
            for sym in active_watchlist:
                w_df = batch_data.get(sym)
                if w_df is None or len(w_df) < 42:
                    continue
                res = analyze_stages(w_df, df_bench)
                last_row = res.iloc[-1]
                st_num = int(last_row["Stage"])
                is_rs_strong = (
                    pd.notna(last_row["RS_Index"])
                    and pd.notna(last_row["RS_Slow"])
                    and (last_row["RS_Index"] > last_row["RS_Slow"])
                )
                has_pb = bool(last_row["PB_10W"])
                has_bo = bool(last_row["S2_Breakout"])

                rows.append(
                    {
                        "代號": sym,
                        "名稱": hk_stock_map.get(sym, "-"),
                        "最新收盤": round(float(last_row["Close"]), 2),
                        "stage_num": st_num,
                        "目前階段": stage_names[st_num],
                        "10W > 20W": "✅" if last_row["MA10"] > last_row["MA20"] else "❌",
                        "10W ATR 乖離": round(float(last_row["ATR_Ext"]), 2) if pd.notna(last_row["ATR_Ext"]) else None,
                        "rs_strong": is_rs_strong,
                        f"RS vs {benchmark}": "強於基準" if is_rs_strong else "弱於基準",
                        "has_pb": has_pb,
                        "10W 拉回買點": "🔵 觸發" if has_pb else "-",
                        "has_bo": has_bo,
                        "S2 突破訊號": "🟢 觸發" if has_bo else "-",
                    }
                )
        if rows:
            screener_df = pd.DataFrame(rows)

    if screener_df is not None and not screener_df.empty:
        if only_stage2:
            screener_df = screener_df[screener_df["stage_num"] == 2]
        if only_pb10:
            screener_df = screener_df[screener_df["has_pb"]]
        if only_s2_bo:
            screener_df = screener_df[screener_df["has_bo"]]
        if only_rs_bull:
            screener_df = screener_df[screener_df["rs_strong"]]

        rs_col_name = f"RS vs {benchmark}" if f"RS vs {benchmark}" in screener_df.columns else "RS vs 2800.HK"
        display_cols = [
            "代號",
            "名稱",
            "最新收盤",
            "目前階段",
            "10W > 20W",
            "10W ATR 乖離",
            rs_col_name,
            "10W 拉回買點",
            "S2 突破訊號",
        ]

        st.caption(f"符合篩選條件共 **{len(screener_df)}** 檔標的")
        if not screener_df.empty:
            st.dataframe(screener_df[display_cols], use_container_width=True, hide_index=True)
            csv_bytes = screener_df[display_cols].to_csv(index=False).encode("utf-8-sig")
            st.download_button(
                label="📥 下載目前篩選結果 CSV",
                data=csv_bytes,
                file_name=f"hk_connect_stage_scan_{datetime.now(HK_TZ).strftime('%Y%m%d')}.csv",
                mime="text/csv",
            )
        else:
            st.info("目前清單中沒有同時符合上述勾選條件的股票，可取消部分勾選條件或切換至「全部港股通清單」查看。")
    else:
        st.info("無法取得觀察清單資料，請檢查代號格式或稍後再試。")
