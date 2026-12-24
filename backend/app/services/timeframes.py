"""Bar sizes ("timeframes") the app works with: how much history to load for each
by default, which ones are intraday, and their Chinese labels.

A leaf module on purpose: the analysis, chart and trade-plan services all need
this table, and they already import one another.
"""
from __future__ import annotations

# Days of history requested by default: enough bars for SMA200 plus its 21-bar
# slope, inside yfinance's intraday limits (1m: the last 7 days, 2m-30m and 90m:
# 60 days, 1h and 4h: 730 days). Those limits keep 90m just short of SMA200.
LOOKBACK_DAYS: dict[str, int] = {
    "1m": 5,
    "2m": 15,
    "5m": 30,
    "15m": 30,
    "30m": 45,
    "90m": 55,
    "60m": 90,
    "1h": 90,
    "4h": 180,
    "1d": 400,
    "5d": 365 * 5,
    "1wk": 365 * 5,
    "1mo": 365 * 20,
}

INTRADAY = {"1m", "2m", "5m", "15m", "30m", "60m", "90m", "1h", "4h"}

LABELS: dict[str, str] = {
    "1m": "1 分鐘",
    "2m": "2 分鐘",
    "5m": "5 分鐘",
    "15m": "15 分鐘",
    "30m": "30 分鐘",
    "90m": "90 分鐘",
    "60m": "1 小時",
    "1h": "1 小時",
    "4h": "4 小時",
    "1d": "日",
    "5d": "5 日",
    "1wk": "週",
    "1mo": "月",
}
