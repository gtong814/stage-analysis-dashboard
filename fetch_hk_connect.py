import json
import os
import re
from datetime import datetime
from zoneinfo import ZoneInfo
import pandas as pd
import requests

HK_TZ = ZoneInfo("Asia/Hong_Kong")
os.makedirs("data", exist_ok=True)

# 基礎港股通核心與熱門標的備援字典
FALLBACK_STOCKS = {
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


def fetch_from_hkex() -> dict:
    """嘗試從港交所互聯互通頁面抓取合資格股份清單"""
    stock_map = {}
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
        "Accept-Language": "zh-HK,zh;q=0.9,en;q=0.8",
    }
    urls = [
        "https://www.hkex.com.hk/mutual-market/stock-connect/eligible-stocks/view-all-eligible-securities?sc_lang=zh-HK",
        "https://www.hkex.com.hk/Mutual-Market/Stock-Connect/Eligible-Stocks/View-All-Eligible-Securities?sc_lang=en",
    ]
    for url in urls:
        try:
            resp = requests.get(url, headers=headers, timeout=20)
            if resp.status_code != 200:
                continue
            tables = pd.read_html(resp.text)
            for tbl in tables:
                if tbl.shape[1] < 2:
                    continue
                for _, row in tbl.iterrows():
                    c_val = str(row.iloc[0]).strip()
                    n_val = str(row.iloc[1]).strip()
                    digits = re.findall(r"\d{4,5}", c_val)
                    if digits:
                        tkr = normalize_hk_ticker(digits[0])
                        if tkr:
                            stock_map[tkr] = "" if n_val.lower() == "nan" else n_val
            if len(stock_map) >= 100:
                break
        except Exception:
            continue
    return stock_map


def main() -> None:
    merged = FALLBACK_STOCKS.copy()
    hkex_stocks = fetch_from_hkex()
    if hkex_stocks:
        merged.update(hkex_stocks)

    sorted_items = sorted(merged.items(), key=lambda x: x[0])
    df_out = pd.DataFrame([{"ticker": k, "name": v} for k, v in sorted_items])
    df_out.to_csv("data/hk_connect_all.csv", index=False, encoding="utf-8-sig")

    payload = {
        "updated_at_hkt": datetime.now(HK_TZ).strftime("%Y-%m-%d %H:%M:%S HKT"),
        "source": "HKEX + Fallback" if hkex_stocks else "Fallback",
        "total_count": len(sorted_items),
        "stocks": [{"ticker": k, "name": v} for k, v in sorted_items],
    }
    with open("data/hk_connect_all.json", "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    print(f"Saved {len(sorted_items)} HK Connect stocks to data/hk_connect_all.csv")


if __name__ == "__main__":
    main()
