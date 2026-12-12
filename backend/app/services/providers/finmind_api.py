"""Thin client for the FinMind open-data API (Taiwan market).

Free tier limits: 300 requests/hour without a token, 600/hour with a free
account token (FINMIND_TOKEN in .env); over the limit the API answers 402.
Docs: https://finmind.github.io/

Used by finmind_provider (adjusted daily prices) and tw_chips (institutional
flows, margin balances).
"""
from __future__ import annotations

from datetime import date

import pandas as pd
import requests

from app.core.config import get_settings
from app.exceptions import UpstreamError

BASE_URL = "https://api.finmindtrade.com/api/v4/data"
TIMEOUT_SECONDS = 60


def to_stock_id(symbol: str) -> str:
    """yfinance-style "2330.TW" / "6488.TWO" -> FinMind's "2330" / "6488"."""
    return symbol.upper().removesuffix(".TWO").removesuffix(".TW")


def fetch(dataset: str, start_date: date, data_id: str | None = None) -> pd.DataFrame:
    """Return one dataset as a DataFrame (empty when FinMind has no rows).

    Raises UpstreamError for quota, permission or server problems, since
    those would fail every symbol in the batch anyway.
    """
    params = {"dataset": dataset, "start_date": start_date.isoformat()}
    if data_id:
        params["data_id"] = data_id
    token = get_settings().finmind_token
    headers = {"Authorization": f"Bearer {token}"} if token else {}

    resp = requests.get(BASE_URL, params=params, headers=headers, timeout=TIMEOUT_SECONDS)
    if resp.status_code == 402:
        raise UpstreamError(
            "FinMind 已達每小時請求上限(未設 token 300 次、免費會員 600 次),"
            "請稍後再試,或到 finmindtrade.com 註冊後在 .env 設定 FINMIND_TOKEN"
        )
    try:
        body = resp.json()
    except ValueError:
        raise UpstreamError(f"FinMind 回應無法解析(status={resp.status_code})") from None
    if resp.status_code != 200 or body.get("status") != 200:
        raise UpstreamError(f"FinMind API 錯誤({dataset}):{str(body.get('msg', ''))[:200]}")
    return pd.DataFrame(body.get("data") or [])
