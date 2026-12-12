"""Load daily OHLC bars for a backtest.

Two sources:
- the configured market-data provider (yfinance by default), reusing the same
  provider layer as the live analysis;
- a user-supplied CSV file (any history the user already has).

Both end up as a PriceData whose bars have Open/High/Low/Close columns (plus
Volume when the source has it) on an ascending DatetimeIndex. Prices should be
split/dividend adjusted so long backtests aren't distorted; yfinance and the
FinMind provider both return adjusted prices. attach_chips() can then add
Taiwan chip columns (institutional flows, margin balances) for strategies that
need them.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from pathlib import Path

import pandas as pd

from app.exceptions import AppError, BadRequestError
from app.services import tw_chips
from app.services.market_service import guess_market
from app.services.providers import finmind_api, get_provider

# When no start date is given, ask the provider for this many days ("everything").
MAX_HISTORY_DAYS = 365 * 60
# Calendar days per trading bar, with margin, to turn warm-up bars into a fetch window.
CALENDAR_DAYS_PER_BAR = 1.5

_PRICE_COLUMNS = ("Open", "High", "Low", "Close")

# Largest believable one-day move on adjusted prices. Taiwan stocks are capped
# at ±10% a day (±7% before 2015-06), so anything bigger is a data problem
# (an unadjusted split / stock dividend, or a bad print). Elsewhere 40% is rare
# enough to be worth a look, though it can be real (AAPL fell 52% on 2000-09-29).
MAX_DAILY_MOVE = {"tw": 0.11}
DEFAULT_MAX_DAILY_MOVE = 0.40
WARNING_SAMPLE_DATES = 3

# How each provider's prices are adjusted, shown in the report header.
_SOURCE_LABELS = {
    "yfinance": "yfinance(還原權息價)",
    "finmind": "FinMind(依除權息、減資、分割自行還原;2003-07 起)",
}

# Chinese names for the optional columns strategies may require.
COLUMN_LABELS = {
    "Volume": "成交量",
    "ForeignNet": "外資買賣超",
    "TrustNet": "投信買賣超",
    "DealerNet": "自營商買賣超",
    "MarginBalance": "融資餘額",
    "ShortBalance": "融券餘額",
}


@dataclass
class PriceData:
    symbol: str
    bars: pd.DataFrame
    source: str
    market: str = "us"  # decides the plausibility limit for daily moves
    notes: list[str] = field(default_factory=list)


def load_from_provider(
    symbol: str, provider_name: str, start: date | None, warmup_bars: int
) -> PriceData:
    """Fetch daily bars, reaching back far enough before `start` to warm up indicators."""
    provider = get_provider(provider_name)
    if provider is None:
        raise BadRequestError(f"未知的資料來源:{provider_name}")
    if not provider.is_ready():
        raise BadRequestError(f"資料來源 {provider_name} 尚未設定金鑰(見 .env)")
    market = guess_market(symbol)
    if market not in provider.supported_markets:
        raise BadRequestError(f"資料來源 {provider_name} 不支援市場 {market}")

    if start is None:
        period_days = MAX_HISTORY_DAYS
    else:
        warmup_days = int(warmup_bars * CALENDAR_DAYS_PER_BAR) + 10
        period_days = (date.today() - start).days + warmup_days

    frames = provider.fetch_all(market, [symbol], period_days, "1d")
    df = frames.get(symbol)
    if df is None:
        raise BadRequestError(f"抓不到 {symbol} 的資料,請確認代號(台股如 2330.TW、加密如 BTC-USD)")
    source = _SOURCE_LABELS.get(provider.name, provider.name)
    return _normalize(df, symbol=symbol, market=market, source=source, notes=[])


def load_csv(path: str | Path) -> PriceData:
    """Read a CSV with a Date column and at least Close (Open/High/Low/Volume optional).

    Column names are matched case-insensitively. If an "Adj Close" column is
    present, all prices are scaled by Adj Close / Close so dividends and
    splits are accounted for without breaking the Open-to-Close relationship.
    """
    path = Path(path)
    if not path.is_file():
        raise BadRequestError(f"找不到 CSV 檔:{path}")

    raw = pd.read_csv(path)
    by_lower = {str(c).strip().lower(): c for c in raw.columns}
    if "date" not in by_lower:
        raise BadRequestError(f"CSV 缺少 Date 欄位(目前欄位:{', '.join(map(str, raw.columns))})")
    if "close" not in by_lower:
        raise BadRequestError(f"CSV 缺少 Close 欄位(目前欄位:{', '.join(map(str, raw.columns))})")

    df = pd.DataFrame(index=pd.to_datetime(raw[by_lower["date"]]).rename("Date"))
    for col in (*_PRICE_COLUMNS, "Volume"):
        if col.lower() in by_lower:
            df[col] = pd.to_numeric(raw[by_lower[col.lower()]], errors="coerce").to_numpy()

    notes: list[str] = []
    if "adj close" in by_lower:
        factor = pd.to_numeric(raw[by_lower["adj close"]], errors="coerce").to_numpy() / df["Close"]
        for col in _PRICE_COLUMNS:
            if col in df:
                df[col] = df[col] * factor
        notes.append("CSV 含 Adj Close,價格已依還原權息比例調整")
    else:
        notes.append("CSV 沒有 Adj Close;若價格未還原權息,股利不會算進報酬")

    market = guess_market(path.stem)  # a file named 2330.TW.csv gets the Taiwan checks
    return _normalize(df, symbol=path.stem, market=market, source=f"CSV:{path.name}", notes=notes)


def _normalize(
    df: pd.DataFrame, symbol: str, market: str, source: str, notes: list[str]
) -> PriceData:
    """Sort, de-duplicate, repair what is certainly broken, and flag what looks wrong."""
    bars = df.copy()
    bars.index = pd.DatetimeIndex(bars.index).tz_localize(None)
    bars = bars[~bars.index.duplicated(keep="last")].sort_index()
    bars = bars[bars["Close"] > 0]  # also drops NaN closes

    if "Open" not in bars:
        # Without opens, "fill at the next bar's open" degrades to the next bar's close.
        bars["Open"] = bars["Close"]
        notes.append("資料沒有 Open 欄位,改以次一根 K 棒的收盤價成交")
    else:
        # A zero / missing open is a bad print; trading at 0 would wipe out the equity.
        bad_open = ~(bars["Open"] > 0)
        bars["Open"] = bars["Open"].where(~bad_open, bars["Close"])
        if bad_open.any():
            notes.append(f"{int(bad_open.sum())} 根 K 棒的開盤價為 0 或缺漏,已改用當天收盤價")

    if "Volume" in bars:
        # A gap would blank out rolling volume averages for weeks; treat it as no trades.
        bars["Volume"] = bars["Volume"].fillna(0)

    if bars.empty:
        raise BadRequestError(f"{symbol} 沒有可用的價格資料")
    keep = [c for c in (*_PRICE_COLUMNS, "Volume") if c in bars]
    return PriceData(symbol=symbol, bars=bars[keep], source=source, market=market, notes=notes)


def implausible_move_warnings(
    bars: pd.DataFrame, market: str, since: pd.Timestamp, until: pd.Timestamp
) -> list[str]:
    """Warn about one-day moves within [since, until] too large to be real (not auto-fixed)."""
    limit = MAX_DAILY_MOVE.get(market, DEFAULT_MAX_DAILY_MOVE)
    prev_close = bars["Close"].shift(1)
    close_move = (bars["Close"] / prev_close - 1).abs()
    open_move = (bars["Open"] / prev_close - 1).abs()
    in_range = (bars.index >= since) & (bars.index <= until)
    suspicious = bars.index[((close_move > limit) | (open_move > limit)) & in_range]
    if suspicious.empty:
        return []
    sample = "、".join(f"{d:%Y-%m-%d}" for d in suspicious[:WARNING_SAMPLE_DATES])
    more = " 等" if len(suspicious) > WARNING_SAMPLE_DATES else ""
    return [
        f"有 {len(suspicious)} 根 K 棒單日漲跌超過 {limit:.0%}(如 {sample}{more}),"
        "可能是未還原的分割/除權或資料錯誤,這檔的結果請保守看待"
    ]


def column_available(bars: pd.DataFrame, column: str) -> bool:
    """Whether bars carry real data in `column` (some sources send all-zero volume)."""
    return column in bars and bool((bars[column].fillna(0) != 0).any())


def attach_chips(data: PriceData, columns: set[str]) -> PriceData:
    """Add the requested Taiwan chip columns (see tw_chips); other markets pass through.

    A failed chip download is noted rather than raised, so price-only
    strategies on the same symbol still run.
    """
    wanted = columns & set(tw_chips.CHIP_COLUMNS)
    if not wanted or data.market != "tw":
        return data
    notes = list(data.notes)
    try:
        bars = tw_chips.attach(data.bars, finmind_api.to_stock_id(data.symbol), wanted)
    except AppError as e:
        notes.append(f"籌碼資料抓取失敗:{e.message}")
        bars = data.bars
    return PriceData(symbol=data.symbol, bars=bars, source=data.source, market=data.market, notes=notes)
