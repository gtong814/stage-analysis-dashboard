import json
import os
from datetime import datetime
from zoneinfo import ZoneInfo
import numpy as np
import pandas as pd
import yfinance as yf

HK_TZ = ZoneInfo("Asia/Hong_Kong")
BENCHMARK = "2800.HK"
STAGE_NAMES = {
    1: "Stage 1 (築底盤整)",
    2: "Stage 2 (上升趨勢)",
    3: "Stage 3 (頭部震盪)",
    4: "Stage 4 (下降趨勢)",
}


def analyze_stock(df: pd.DataFrame, bench_close: pd.Series) -> dict | None:
    if df is None or df.empty or len(df) < 42:
        return None
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    data = df.dropna(subset=["Close"]).copy()
    if len(data) < 42:
        return None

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
    data["ATR"] = tr.rolling(10).mean()
    data["ATR_Ext"] = (data["Close"] - data["MA10"]) / data["ATR"]

    ma30_slope = data["MA30"] - data["MA30"].shift(4)
    ma40_slope = data["MA40"] - data["MA40"].shift(4)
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

    recent_peak = data["High"].rolling(5).max()
    recent_low = data["Low"].rolling(3).min()
    had_pb = (data["High"] < recent_peak) & (data["Low"] <= recent_low)
    touched_10w = (data["Low"] <= data["MA10"] + 0.5 * data["ATR"]) & (data["Low"] >= data["MA20"])
    held_support = (data["Close"] >= data["MA10"]) & (data["Close"] >= (data["High"] + data["Low"]) / 2)
    ctrl_vol = data["Volume"] < (data["VolMA20"] * 1.8)
    raw_pb = (data["Stage"] == 2) & had_pb & touched_10w & held_support & ctrl_vol & (~data["S2_Breakout"])
    data["PB_10W"] = raw_pb & (~raw_pb.shift(1, fill_value=False))

    rs_strong = False
    if bench_close is not None and not bench_close.empty:
        aligned_bench = bench_close.reindex(data.index, method="ffill")
        rs_raw = data["Close"] / aligned_bench
        first_valid = rs_raw.dropna().iloc[0] if not rs_raw.dropna().empty else np.nan
        if pd.notna(first_valid) and first_valid != 0:
            rs_idx = (rs_raw / first_valid) * 100.0
            rs_slow = rs_idx.rolling(21).mean()
            if pd.notna(rs_idx.iloc[-1]) and pd.notna(rs_slow.iloc[-1]):
                rs_strong = bool(rs_idx.iloc[-1] > rs_slow.iloc[-1])

    last = data.iloc[-1]
    st_num = int(last["Stage"])
    return {
        "latest_close": round(float(last["Close"]), 2),
        "stage_num": st_num,
        "stage": STAGE_NAMES[st_num],
        "ma10_gt_ma20": bool(last["MA10"] > last["MA20"]),
        "atr_ext_10w": round(float(last["ATR_Ext"]), 2) if pd.notna(last["ATR_Ext"]) else None,
        "rs_strong": rs_strong,
        "pb_10w": bool(last["PB_10W"]),
        "s2_breakout": bool(last["S2_Breakout"]),
    }


def main() -> None:
    os.makedirs("data", exist_ok=True)
    csv_path = "data/hk_connect_all.csv"
    if not os.path.exists(csv_path):
        raise FileNotFoundError("Missing data/hk_connect_all.csv. Run fetch_hk_connect.py first.")

    stocks_df = pd.read_csv(csv_path, dtype=str)
    stock_map = {str(r["ticker"]).strip(): str(r.get("name", "")).strip() for _, r in stocks_df.iterrows()}
    tickers = list(stock_map.keys())

    bench_df = yf.download(BENCHMARK, period="2y", interval="1wk", auto_adjust=True, progress=False)
    if isinstance(bench_df.columns, pd.MultiIndex):
        bench_df.columns = bench_df.columns.get_level_values(0)
    bench_close = bench_df["Close"] if not bench_df.empty else pd.Series(dtype=float)

    results = []
    batch_size = 60
    for i in range(0, len(tickers), batch_size):
        chunk = tickers[i : i + batch_size]
        raw = yf.download(
            chunk,
            period="2y",
            interval="1wk",
            group_by="ticker",
            auto_adjust=True,
            threads=True,
            progress=False,
        )
        if raw.empty:
            continue

        for sym in chunk:
            sub = raw if len(chunk) == 1 else (raw[sym] if sym in raw.columns.get_level_values(0) else None)
            metrics = analyze_stock(sub, bench_close)
            if metrics:
                results.append(
                    {
                        "代號": sym,
                        "名稱": stock_map.get(sym, "-"),
                        "最新收盤": metrics["latest_close"],
                        "stage_num": metrics["stage_num"],
                        "目前階段": metrics["stage"],
                        "10W > 20W": "✅" if metrics["ma10_gt_ma20"] else "❌",
                        "10W ATR 乖離": metrics["atr_ext_10w"],
                        "rs_strong": metrics["rs_strong"],
                        "RS vs 2800.HK": "強於基準" if metrics["rs_strong"] else "弱於基準",
                        "has_pb": metrics["pb_10w"],
                        "10W 拉回買點": "🔵 觸發" if metrics["pb_10w"] else "-",
                        "has_bo": metrics["s2_breakout"],
                        "S2 突破訊號": "🟢 觸發" if metrics["s2_breakout"] else "-",
                    }
                )

    out_df = pd.DataFrame(results)
    out_df.to_csv("data/latest_scan.csv", index=False, encoding="utf-8-sig")

    summary = {
        "updated_at_hkt": datetime.now(HK_TZ).strftime("%Y-%m-%d %H:%M:%S HKT"),
        "universe_count": len(tickers),
        "scanned_count": len(out_df),
        "stage2_count": int((out_df["stage_num"] == 2).sum()) if not out_df.empty else 0,
        "pb10_count": int(out_df["has_pb"].sum()) if not out_df.empty else 0,
        "s2_breakout_count": int(out_df["has_bo"].sum()) if not out_df.empty else 0,
    }
    with open("data/scan_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    print("Scan completed:", summary)


if __name__ == "__main__":
    main()
