"""Indicator registry: each technical indicator is a named entry that turns
an OHLCV DataFrame into brief lines.

market_service composes a symbol summary from the entries the caller
selected (checkboxes on the dashboard / schedule page), so adding a new indicator
means writing one compute function and registering it below -- no changes
to the brief-building or API plumbing.

Registry order defines both the line order inside a brief and the checkbox
order in the frontend. The entries marked default=True reproduce the
pre-registry brief exactly, so requests that don't pick indicators keep the
old behavior.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import pandas as pd


def _fmt(x) -> str:
    try:
        v = float(x)
    except (TypeError, ValueError):
        return "—"
    if v != v:  # NaN
        return "—"
    if abs(v) >= 1000:
        return f"{v:,.2f}"
    if abs(v) >= 1:
        return f"{v:.2f}"
    return f"{v:.4f}"


def _rsi(series: pd.Series, period: int = 14) -> pd.Series:
    delta = series.diff()
    gain = delta.clip(lower=0).ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    loss = (-delta.clip(upper=0)).ewm(alpha=1 / period, min_periods=period, adjust=False).mean()
    rsi = 100 - 100 / (1 + gain / loss)
    # All-gain window: loss == 0 makes rs undefined/inf; RSI is 100 by definition.
    return rsi.mask((loss == 0) & (gain > 0), 100.0)


# Each compute takes the raw DataFrame (for High/Low) plus the NaN-dropped
# Close series every indicator needs, and returns ready-to-emit brief lines.
ComputeFn = Callable[[pd.DataFrame, pd.Series], list[str]]


def _sma(df: pd.DataFrame, close: pd.Series) -> list[str]:
    sma20 = close.rolling(20).mean().iloc[-1]
    sma50 = close.rolling(50).mean().iloc[-1]
    return [f"- SMA20 / SMA50:{_fmt(sma20)} / {_fmt(sma50)}"]


def _sma200(df: pd.DataFrame, close: pd.Series) -> list[str]:
    sma200 = close.rolling(200).mean()
    # SMA200 slope over ~1 trading month; needs 200+20 bars, else "—".
    now = sma200.iloc[-1]
    ref = sma200.iloc[-21] if len(sma200) >= 221 else float("nan")
    if pd.isna(now) or pd.isna(ref):
        direction = "—"
    elif now > ref * 1.001:
        direction = "上升"
    elif now < ref * 0.999:
        direction = "下降"
    else:
        direction = "走平"
    return [f"- SMA200:{_fmt(now)}（方向:{direction}）"]


def _rsi14(df: pd.DataFrame, close: pd.Series) -> list[str]:
    return [f"- RSI(14):{_fmt(_rsi(close).iloc[-1])}"]


def _range60(df: pd.DataFrame, close: pd.Series) -> list[str]:
    hi = close.tail(60).max()
    lo = close.tail(60).min()
    return [f"- 近60根 高/低:{_fmt(hi)} / {_fmt(lo)}"]


def _macd(df: pd.DataFrame, close: pd.Series) -> list[str]:
    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    macd = ema12 - ema26
    signal = macd.ewm(span=9, adjust=False).mean()
    hist = macd - signal
    return [
        f"- MACD(12,26,9):{_fmt(macd.iloc[-1])}"
        f"（訊號 {_fmt(signal.iloc[-1])}，柱 {_fmt(hist.iloc[-1])}）"
    ]


def _bollinger(df: pd.DataFrame, close: pd.Series) -> list[str]:
    mid = close.rolling(20).mean().iloc[-1]
    std = close.rolling(20).std().iloc[-1]
    upper = mid + 2 * std
    lower = mid - 2 * std
    band = upper - lower
    pct_b = (close.iloc[-1] - lower) / band if band and band == band else float("nan")
    return [
        f"- 布林(20,2σ):上 {_fmt(upper)} / 中 {_fmt(mid)} / 下 {_fmt(lower)}"
        f"（%B {_fmt(pct_b)}）"
    ]


def _atr(df: pd.DataFrame, close: pd.Series) -> list[str]:
    if not {"High", "Low", "Close"}.issubset(df.columns):
        return ["- ATR(14):—（缺 High/Low 資料）"]
    prev_close = df["Close"].shift(1)
    tr = pd.concat(
        [
            df["High"] - df["Low"],
            (df["High"] - prev_close).abs(),
            (df["Low"] - prev_close).abs(),
        ],
        axis=1,
    ).max(axis=1)
    # Wilder smoothing, same alpha convention as _rsi.
    atr = tr.ewm(alpha=1 / 14, min_periods=14, adjust=False).mean()
    return [f"- ATR(14):{_fmt(atr.iloc[-1])}"]


def _volatility(df: pd.DataFrame, close: pd.Series) -> list[str]:
    # Std of 20-bar returns, annualized with 252 (exact for daily bars,
    # a rough scale for other intervals -- the brief states the basis).
    vol = close.pct_change().rolling(20).std().iloc[-1] * (252**0.5) * 100
    return [f"- 年化波動率(近20根，日線基準):{_fmt(vol)}%"]


# A swing high (low) is a bar whose High (Low) is the extreme of this many
# bars on each side, so the newest bars can't qualify until confirmed.
_SWING_WINDOW = 5
_SWING_COUNT = 3


def _swings(df: pd.DataFrame, close: pd.Series) -> list[str]:
    high = df["High"].dropna() if "High" in df.columns else close
    low = df["Low"].dropna() if "Low" in df.columns else close
    span = 2 * _SWING_WINDOW + 1
    swing_highs = high[high == high.rolling(span, center=True).max()].tail(_SWING_COUNT)
    swing_lows = low[low == low.rolling(span, center=True).min()].tail(_SWING_COUNT)

    # Each point is tagged with its bar time when the index has one: time of
    # day for intraday bars, the date for daily and longer bars.
    index = close.index
    if isinstance(index, pd.DatetimeIndex):
        intraday = bool(((index.hour != 0) | (index.minute != 0)).any())
        time_format = "%m-%d %H:%M" if intraday else "%Y-%m-%d"
    else:
        time_format = None

    def describe(points: pd.Series) -> str:
        if points.empty:
            return "—"
        if time_format is None:
            return "、".join(_fmt(v) for v in points)
        return "、".join(f"{_fmt(v)}({ts:{time_format}})" for ts, v in points.items())

    return [
        f"- 近期轉折高點(舊→新):{describe(swing_highs)}",
        f"- 近期轉折低點(舊→新):{describe(swing_lows)}",
    ]


def _volume(df: pd.DataFrame, close: pd.Series) -> list[str]:
    if "Volume" not in df.columns:
        return ["- 成交量:—（無成交量資料）"]
    volume = df["Volume"].fillna(0)
    average = volume.iloc[-21:-1].mean()  # the 20 bars before the latest one
    if len(volume) < 21 or not average:
        return ["- 成交量:—（資料不足）"]
    ratio = volume.iloc[-1] / average
    return [f"- 成交量:最新 {_fmt(volume.iloc[-1])}（為前20根均量的 {ratio:.2f} 倍）"]


@dataclass(frozen=True)
class Indicator:
    name: str
    label: str
    description: str
    default: bool
    compute: ComputeFn


REGISTRY: dict[str, Indicator] = {
    ind.name: ind
    for ind in (
        Indicator("sma", "SMA20/50", "短中期趨勢均線", True, _sma),
        Indicator("sma200", "SMA200", "200日均線與近一個月方向", True, _sma200),
        Indicator("rsi", "RSI(14)", "相對強弱指標，>70 偏超買、<30 偏超賣", True, _rsi14),
        Indicator("range60", "近60根高低", "近期支撐 / 壓力參考", True, _range60),
        Indicator("macd", "MACD(12,26,9)", "趨勢動能與快慢線交叉", False, _macd),
        Indicator("bollinger", "布林通道(20,2σ)", "波動區間與 %B 相對位置", False, _bollinger),
        Indicator("atr", "ATR(14)", "平均真實波幅，衡量波動幅度", False, _atr),
        Indicator("volatility", "年化波動率", "近20根報酬標準差年化", False, _volatility),
        Indicator("swings", "轉折高低點", "近期已確認的波段高點 / 低點(前後各5根)", False, _swings),
        Indicator("volume", "量比", "最新成交量相對前20根均量", False, _volume),
    )
}


def default_names() -> list[str]:
    return [ind.name for ind in REGISTRY.values() if ind.default]


def resolve(names: list[str] | None) -> list[Indicator]:
    """Map requested names to registry entries, in registry order.

    None means "the defaults" (legacy brief); an explicit empty list means
    "no optional indicators" and is honored as such. Unknown names raise
    ValueError -- analysis_service turns that into a 400 with this message.
    """
    if names is None:
        names = default_names()
    unknown = [n for n in names if n not in REGISTRY]
    if unknown:
        available = ", ".join(REGISTRY)
        raise ValueError(f"未知的指標:{', '.join(unknown)}。可用指標:{available}")
    chosen = set(names)
    return [ind for ind in REGISTRY.values() if ind.name in chosen]


def indicators_info() -> list[dict]:
    """Serializable summary for GET /api/ (RootInfo.indicators)."""
    return [
        {"name": i.name, "label": i.label, "description": i.description, "default": i.default}
        for i in REGISTRY.values()
    ]
