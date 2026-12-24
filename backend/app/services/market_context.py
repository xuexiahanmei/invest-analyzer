"""Facts for the AI brief that price bars can't show: the next earnings date,
Taiwan chips (籌碼) and scheduled macro releases.

Best effort by design: a lookup that fails becomes a line saying so and never
fails the analysis. Every date and figure comes from Yahoo Finance (earnings,
economic calendar) or FinMind (chips), so the model can reason about events
without recalling any from memory.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

import pandas as pd
import yfinance as yf
from yfinance.calendars import CalendarQuery

from app.exceptions import AppError
from app.services import tw_chips
from app.services.providers import finmind_api

log = logging.getLogger("invest.market_context")

# --- macro releases ---
MACRO_PAST_DAYS = 7
MACRO_AHEAD_DAYS = 21
_CALENDAR_PAGE_SIZE = 100  # Yahoo's maximum
_CALENDAR_MAX_PAGES = 10

# Whose releases matter to each market; Taiwan stocks and crypto trade on US data too.
_COUNTRIES = {"us": ["US"], "crypto": ["US"], "tw": ["TW", "US"]}
_COUNTRY_CLOCK = {
    "US": ("美國", ZoneInfo("America/New_York"), "美東"),
    "TW": ("台灣", ZoneInfo("Asia/Taipei"), "台北"),
}

# Yahoo lists over a hundred releases on a busy day. Only these reach the brief:
# Yahoo's event name (without its trailing "*") -> the label shown.
_KEY_RELEASES = {
    "US": {
        "FOMC Decision Fed Funds Tgt Rate": "FOMC 利率決議(%)",
        "Non-Farm Payrolls": "非農就業人數(千人)",
        "Unemployment Rate": "失業率(%)",
        "Average Earnings MM": "平均時薪月增率(%)",
        "CPI YY, NSA": "CPI 年增率(%)",
        "CPI MM, SA": "CPI 月增率(%)",
        "Core CPI YY, NSA": "核心 CPI 年增率(%)",
        "Core CPI MM, SA": "核心 CPI 月增率(%)",
        "PPI Final Demand YY": "PPI 年增率(%)",
        "PCE Price Index YY": "PCE 年增率(%)",
        "Core PCE Price Index YY": "核心 PCE 年增率(%)",
        "Retail Sales MM": "零售銷售月增率(%)",
        "GDP Advance": "GDP 初值(季增年率 %)",
        "GDP 2nd Estimate": "GDP 修正值(季增年率 %)",
        "GDP Final": "GDP 終值(季增年率 %)",
        "ISM Manufacturing PMI": "ISM 製造業 PMI",
        "ISM N-Mfg PMI": "ISM 服務業 PMI",
    },
    "TW": {
        "Discount Rate": "央行重貼現率(%)",
        "CPI YY NSA": "CPI 年增率(%)",
        "Export Orders YY": "外銷訂單年增率(%)",
        "GDP YY Prelim": "GDP 初值(年增率 %)",
        "GDP YY Revised": "GDP 修正值(年增率 %)",
    },
}

# --- Taiwan chips ---
_CHIP_HISTORY_DAYS = 50  # calendar days: 20 trading days even across Lunar New Year
_SHARES_PER_LOT = 1000
_FLOW_LABELS = {"ForeignNet": "外資", "TrustNet": "投信", "DealerNet": "自營商"}
_BALANCE_LABELS = {"MarginBalance": "融資餘額", "ShortBalance": "融券餘額"}


def symbol_lines(symbol: str, market: str) -> list[str]:
    """Extra brief lines for one symbol; crypto has neither earnings nor chips."""
    if market == "crypto":
        return []
    lines = [_earnings_line(symbol)]
    if market == "tw":
        lines += _chip_lines(symbol)
    return lines


def macro_section(market: str) -> str:
    """Key releases of the past week (with results) and the coming weeks, oldest first."""
    now = datetime.now(timezone.utc)
    start = now.date() - timedelta(days=MACRO_PAST_DAYS)
    end = now.date() + timedelta(days=MACRO_AHEAD_DAYS + 1)  # midnight: covers the whole last day
    lines = [f"## 總經事件(過去 {MACRO_PAST_DAYS} 天與未來 {MACRO_AHEAD_DAYS} 天,Yahoo Finance 經濟日曆)"]
    try:
        events: list[tuple[pd.Timestamp, str]] = []
        for country in _COUNTRIES.get(market, []):
            events += _key_events(country, _releases(country, start, end), now)
    except Exception as e:  # noqa: BLE001 -- the brief is still useful without the calendar
        log.warning("Economic calendar lookup failed: %s", e)
        return "\n".join([*lines, "(查詢失敗,沒有事件資料可用)"])
    lines += [text for _, text in sorted(events)] or ["(這段期間沒有重要數據公布)"]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Network lookups (tests replace these)
# ---------------------------------------------------------------------------

def _earnings_calendar(symbol: str) -> dict:
    """Yahoo's earnings info for one stock; empty when it has none (e.g. ETFs, indexes)
    and also when Yahoo refused the request, which yfinance only logs."""
    return yf.Ticker(symbol).calendar or {}


def _releases(country: str, start: date, end: date) -> pd.DataFrame:
    """Every economic release of one country within [start, end].

    yfinance's public method can only filter by date, which means paging through
    the whole world's releases; the same request with a country condition added
    returns one country in a page or two.
    """
    query = CalendarQuery("and", [
        CalendarQuery("gte", ["startdatetime", start.isoformat()]),
        CalendarQuery("lte", ["startdatetime", end.isoformat()]),
        CalendarQuery("eq", ["country_code", country]),
    ])
    calendars = yf.Calendars()
    pages: list[pd.DataFrame] = []
    while len(pages) < _CALENDAR_MAX_PAGES:
        page = calendars._get_data(
            "economic_event", query, limit=_CALENDAR_PAGE_SIZE,
            offset=_CALENDAR_PAGE_SIZE * len(pages), force=True,
        )
        pages.append(page)
        if len(page) < _CALENDAR_PAGE_SIZE:
            break
    return pd.concat(pages)


def _chip_frames(symbol: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Recent institutional flows (shares) and margin balances (lots) of one Taiwan stock."""
    stock_id = finmind_api.to_stock_id(symbol)
    start = date.today() - timedelta(days=_CHIP_HISTORY_DAYS)
    return tw_chips.institutional_net(stock_id, start), tw_chips.margin_balances(stock_id, start)


# ---------------------------------------------------------------------------
# Formatting
# ---------------------------------------------------------------------------

def _earnings_line(symbol: str) -> str:
    try:
        info = _earnings_calendar(symbol)
    except Exception as e:  # noqa: BLE001
        log.warning("Earnings date lookup failed for %s: %s", symbol, e)
        return "- 財報日:查詢失敗"

    dates = info.get("Earnings Date") or []
    if not dates:
        return "- 財報日:查不到(ETF 沒有財報;個股則是 Yahoo Finance 沒提供或暫時拒絕查詢)"
    today = date.today()
    upcoming = sorted(d for d in dates if d >= today)
    if not upcoming:
        return f"- 財報日:上次是 {max(dates)},下次日期還沒公布"

    first, last = upcoming[0], upcoming[-1]
    when = f"{first}" if first == last else f"{first} 到 {last} 之間"
    eps = info.get("Earnings Average")
    expected = f",市場預期 EPS {eps:.2f}" if eps is not None else ""
    return f"- 下次財報日:{when}({(first - today).days} 天後{expected})"


def _key_events(country: str, releases: pd.DataFrame, now: datetime) -> list[tuple[pd.Timestamp, str]]:
    """The releases worth showing, as (time, brief line)."""
    labels = _KEY_RELEASES[country]
    country_name, zone, clock_name = _COUNTRY_CLOCK[country]
    events = []
    for name, row in releases.iterrows():
        label = labels.get(str(name).rstrip("* "))
        if label is None:
            continue
        when = pd.Timestamp(row["Event Time"])
        if pd.notna(row["Actual"]):
            figures = [f"實際 {row['Actual']:g}"]
        else:
            figures = ["尚未公布" if when > now else "實際值未提供"]
        if pd.notna(row["Expected"]):
            figures.append(f"市場預期 {row['Expected']:g}")
        if pd.notna(row["Last"]):
            revised = f"(修正為 {row['Revised']:g})" if pd.notna(row["Revised"]) else ""
            figures.append(f"前值 {row['Last']:g}{revised}")
        period = f"[{row['For']}]" if pd.notna(row["For"]) and row["For"] != "N/A" else ""
        local = f"{when.tz_convert(zone):%Y-%m-%d %H:%M}"
        events.append((when, f"- {local}({clock_name}){country_name} {label}{period}:{','.join(figures)}"))
    return events


def _chip_lines(symbol: str) -> list[str]:
    try:
        flows, balances = _chip_frames(symbol)
    except AppError as e:  # quota or permission problem, already readable
        return [f"- 籌碼:抓取失敗({e.message})"]
    except Exception as e:  # noqa: BLE001
        log.warning("Chip lookup failed for %s: %s", symbol, e)
        return ["- 籌碼:抓取失敗"]
    if flows.empty:
        return ["- 籌碼:FinMind 沒有這檔的資料"]

    lines = [f"- 籌碼(FinMind,截至 {flows.index[-1]:%Y-%m-%d},單位:張)"]
    lots = flows / _SHARES_PER_LOT
    for column, label in _FLOW_LABELS.items():
        recent = "、".join(f"{v:+,.0f}" for v in lots[column].tail(5))
        lines.append(
            f"  - {label}買賣超近 5 日(舊→新):{recent}"
            f"(5 日合計 {lots[column].tail(5).sum():+,.0f},20 日合計 {lots[column].tail(20).sum():+,.0f})"
        )
    for column, label in _BALANCE_LABELS.items():
        balance = balances[column].dropna()
        if balance.empty:
            continue
        latest = balance.iloc[-1]
        before = balance.iloc[-6] if len(balance) > 5 else 0
        change = f"(較 5 日前 {(latest / before - 1) * 100:+.1f}%)" if before else ""
        lines.append(f"  - {label}:{latest:,.0f}{change}")
    return lines
