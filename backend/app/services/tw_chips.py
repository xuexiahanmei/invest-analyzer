"""Taiwan chip data (籌碼) from FinMind, aligned to daily price bars.

Columns added next to the price bars:
- ForeignNet / TrustNet / DealerNet: net shares bought (buy - sell, in shares)
  by foreign investors (外資, incl. foreign dealers) / investment trusts (投信) /
  dealers (自營商, proprietary + hedging). FinMind coverage starts 2012-05.
- MarginBalance / ShortBalance: margin purchase / short sale balance (融資 /
  融券餘額, in lots of 1,000 shares). FinMind coverage starts 2001.

Before a dataset's first date the columns stay NaN ("no data", so strategies
can tell it apart from "no buying"); after it, a missing day counts as zero
flow and balances carry forward.
"""
from __future__ import annotations

from datetime import date

import pandas as pd

from app.services.providers import finmind_api

INSTITUTIONAL_COLUMNS = ("ForeignNet", "TrustNet", "DealerNet")
MARGIN_COLUMNS = ("MarginBalance", "ShortBalance")
CHIP_COLUMNS = INSTITUTIONAL_COLUMNS + MARGIN_COLUMNS

# FinMind investor names -> our columns (names changed over the years, e.g.
# "Dealer" was split into Dealer_self / Dealer_Hedging in 2014-12).
_INVESTOR_COLUMN = {
    "Foreign_Investor": "ForeignNet",
    "Foreign_Dealer_Self": "ForeignNet",
    "Investment_Trust": "TrustNet",
    "Dealer": "DealerNet",
    "Dealer_self": "DealerNet",
    "Dealer_Hedging": "DealerNet",
}


def institutional_net(stock_id: str, start: date) -> pd.DataFrame:
    raw = finmind_api.fetch("TaiwanStockInstitutionalInvestorsBuySell", start, stock_id)
    if raw.empty:
        return pd.DataFrame(columns=list(INSTITUTIONAL_COLUMNS), dtype=float)
    raw = raw.assign(column=raw["name"].map(_INVESTOR_COLUMN), net=raw["buy"] - raw["sell"])
    table = raw.dropna(subset=["column"]).pivot_table(
        index="date", columns="column", values="net", aggfunc="sum", fill_value=0
    )
    table.index = pd.to_datetime(table.index)
    return table.reindex(columns=list(INSTITUTIONAL_COLUMNS), fill_value=0).astype(float)


def margin_balances(stock_id: str, start: date) -> pd.DataFrame:
    raw = finmind_api.fetch("TaiwanStockMarginPurchaseShortSale", start, stock_id)
    if raw.empty:
        return pd.DataFrame(columns=list(MARGIN_COLUMNS), dtype=float)
    table = pd.DataFrame(
        {
            "MarginBalance": raw["MarginPurchaseTodayBalance"].to_numpy(dtype=float),
            "ShortBalance": raw["ShortSaleTodayBalance"].to_numpy(dtype=float),
        },
        index=pd.to_datetime(raw["date"]),
    )
    return table[~table.index.duplicated(keep="last")].sort_index()


def attach(bars: pd.DataFrame, stock_id: str, columns: set[str]) -> pd.DataFrame:
    """Return a copy of bars with the chip datasets that the requested columns need."""
    out = bars.copy()
    start = bars.index[0].date()

    if columns & set(INSTITUTIONAL_COLUMNS):
        flows = institutional_net(stock_id, start).reindex(bars.index)
        with_data = flows.dropna(how="all").index
        if not with_data.empty:
            covered = flows.index >= with_data[0]
            flows.loc[covered] = flows.loc[covered].fillna(0)
        out[list(INSTITUTIONAL_COLUMNS)] = flows

    if columns & set(MARGIN_COLUMNS):
        balances = margin_balances(stock_id, start).reindex(bars.index).ffill()
        out[list(MARGIN_COLUMNS)] = balances

    return out
