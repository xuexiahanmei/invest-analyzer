"""The US stock universe for scans: every listed common stock and its daily bars."""
from __future__ import annotations

import csv
import re
from collections.abc import Callable
from datetime import datetime, time
from zoneinfo import ZoneInfo

import pandas as pd
import requests
import yfinance as yf

from app.exceptions import UpstreamError
from app.services.scan.vcp import Bars

# Official symbol directory, updated daily. File name -> its symbol column.
_DIRECTORY_URL = "https://www.nasdaqtrader.com/dynamic/SymDir/{name}.txt"
_DIRECTORIES = {"nasdaqlisted": "Symbol", "otherlisted": "ACT Symbol"}

# Listings that are not common stock, recognized by their security name.
_NOT_COMMON_STOCK = re.compile(
    r"warrant|\brights?\b|\bunits?\b|preferred (stock|shares?|securities)|cumulative|perpetual|%|"
    r"\bnotes?\b|debenture|\bfund\b|acquisition corp",
    re.IGNORECASE,
)
# Where the company name ends and the share class begins.
_SHARE_CLASS = re.compile(r" - | (?:Class [A-Z] )?(?:Common|Ordinary|American Depositary)\b")

HISTORY = "2y"  # about 500 bars: VCP needs 273 plus room for its swings to settle
_CHUNK_SIZE = 200
_MIN_COVERAGE = 0.9  # below this share of usable stocks, RS percentiles are meaningless
_MIN_DAY_COVERAGE = 0.5  # share of stocks with a bar for a day to count as a trading day

_NEW_YORK = ZoneInfo("America/New_York")
_CLOSE_SETTLED = time(16, 15)  # a little after the 16:00 close, for Yahoo to catch up


def us_common_stocks() -> dict[str, str]:
    """Yahoo ticker -> company name, without ETFs, test issues, preferreds, warrants, ..."""
    stocks: dict[str, str] = {}
    for name, symbol_column in _DIRECTORIES.items():
        try:
            resp = requests.get(_DIRECTORY_URL.format(name=name), timeout=60)
            resp.raise_for_status()
        except requests.RequestException as e:
            raise UpstreamError("抓不到美股代號清單(nasdaqtrader.com),請稍後再試") from e
        for row in csv.DictReader(resp.text.splitlines(), delimiter="|"):
            symbol, security = row[symbol_column], row["Security Name"]
            if row["ETF"] != "N" or row["Test Issue"] != "N":  # also drops the file's footer line
                continue
            if "$" in symbol or _NOT_COMMON_STOCK.search(security):
                continue
            stocks[symbol.replace(".", "-")] = _SHARE_CLASS.split(security)[0].strip()
    return stocks


def download_bars(symbols: list[str], on_progress: Callable[[int], None]) -> Bars:
    """Two years of finished daily bars, split-adjusted (like a chart) but not for dividends.

    `on_progress` receives the number of symbols done after every chunk.
    """
    chunks: list[pd.DataFrame] = []
    for start in range(0, len(symbols), _CHUNK_SIZE):
        chunk = symbols[start:start + _CHUNK_SIZE]
        chunks.append(yf.download(chunk, period=HISTORY, interval="1d", auto_adjust=False, progress=False))
        on_progress(start + len(chunk))
    table = pd.concat(chunks, axis=1).sort_index()
    _check_coverage(table["Close"], len(symbols))
    table = finished_days(table, datetime.now(_NEW_YORK))
    return Bars(high=table["High"], low=table["Low"], close=table["Close"], volume=table["Volume"])


def finished_days(table: pd.DataFrame, now: datetime) -> pd.DataFrame:
    """Only the days the screen can judge: closed, and covered for most stocks.

    Today's bar keeps moving until the close. And around the open, Yahoo often
    misses yesterday's bar for nearly every stock; it comes back later.
    """
    now = now.astimezone(_NEW_YORK)
    if table.index[-1].date() == now.date() and now.time() < _CLOSE_SETTLED:
        table = table.iloc[:-1]
    return table[table["Close"].notna().mean(axis=1) >= _MIN_DAY_COVERAGE]


def _check_coverage(close: pd.DataFrame, requested: int) -> None:
    """Refuse a patchy download (rate limit, network trouble) instead of screening it."""
    usable = int(close.iloc[-5:].notna().any().sum()) if len(close) else 0
    if usable < _MIN_COVERAGE * requested:
        raise UpstreamError(f"股價只抓到 {usable} / {requested} 檔,結果不可靠,請稍後再試")
