# Stage Analysis & Relative Strength Dashboard (2800.HK / Global)

An interactive weekly trend-following dashboard and watchlist screener inspired by Stan Weinstein's Stage Analysis framework and Ted Zhang's institutional workflow.

## Features
- **Four-Stage Classification (Weekly):** Uses 10W, 20W, 30W, and 40W Simple Moving Averages + 30W/40W slope detection to classify Stage 1 (Basing), Stage 2 (Uptrend), Stage 3 (Topping), and Stage 4 (Downtrend).
- **Signal Detection:** Flags Stage 2 Breakouts (`S2 BO`), 3-Week Pullbacks to the 10W MA (`10W Pullback`), and High-Volume Reversals (`HVE Rev`).
- **ATR Extension:** Measures distance from the 10W MA in ATR multiples to spot overextended runs.
- **Relative Strength (RS) Subchart:** Normalizes stock performance against a benchmark (`2800.HK` by default, or `SPY`, `QQQ`, etc.) with 8W & 21W RS MAs.
- **Watchlist Screener:** Scans a custom list of tickers in one click and summarizes their current stage, ATR extension, and RS trend.
- **TradingView Pine Script v6:** Includes matching overlay and RS subchart indicators in `/tradingview`.

## Quick Start

1. **Clone the repository:**
   ```bash
   git clone [https://github.com/yourusername/stage-analysis-dashboard.git](https://github.com/yourusername/stage-analysis-dashboard.git)
   cd stage-analysis-dashboard
