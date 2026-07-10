"""Paper-portfolio tests: fully offline (the provider is a fake object and
portfolio_repository points at a throwaway temp SQLite file).

Covers: import validation + dedupe, the three refresh scenarios (stop hit /
confirm-only / same-day both -> conservative stop), entry-price backfill
(incl. the entry-date roll-forward), the frozen-at-exit SPY window, the
hand-computed summary math, and DELETE success/404.
"""
from __future__ import annotations

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import app
from app.repositories import portfolio_repository
from app.services import portfolio_service


@pytest.fixture
def portfolio_db(tmp_path, monkeypatch):
    """Point portfolio_repository at a fresh temp database and initialize it."""
    db_path = tmp_path / "portfolio.db"
    monkeypatch.setattr(
        portfolio_repository, "get_settings", lambda: Settings(db_path=str(db_path))
    )
    portfolio_repository.init_db()
    return db_path


@pytest.fixture
def client(portfolio_db):
    # No context manager -> lifespan (and the scheduler) never starts.
    return TestClient(app)


class FakeProvider:
    """Stand-in Provider: fetch_all() serves canned DataFrames, records calls."""

    name = "fake"
    label = "Fake"
    supported_markets = {"us", "crypto", "tw"}
    supported_intervals = {"1d"}

    def __init__(self, frames: dict):
        self.frames = frames
        self.calls: list[tuple] = []

    def is_ready(self) -> bool:
        return True

    def fetch_all(self, market, symbols, period_days, interval):
        self.calls.append((market, tuple(sorted(symbols)), period_days, interval))
        return {sym: self.frames.get(sym) for sym in symbols}


def _df(rows: list[tuple]) -> pd.DataFrame:
    """rows: (date, high, low, close) -> provider-shaped OHLCV DataFrame."""
    return pd.DataFrame(
        {
            "Open": [r[3] for r in rows],
            "High": [r[1] for r in rows],
            "Low": [r[2] for r in rows],
            "Close": [r[3] for r in rows],
            "Volume": [0] * len(rows),
        },
        index=pd.to_datetime([r[0] for r in rows]),
    )


_SPY_DF = _df(
    [
        ("2025-06-02", 500.0, 495.0, 498.0),
        ("2025-06-03", 502.0, 497.0, 500.0),
        ("2025-06-04", 504.0, 499.0, 502.0),
        ("2025-06-05", 506.0, 501.0, 504.0),
        ("2025-06-06", 508.0, 503.0, 506.0),
    ]
)


def _use_provider(monkeypatch, frames: dict) -> FakeProvider:
    fake = FakeProvider(frames)
    monkeypatch.setattr(portfolio_service.providers, "get_provider", lambda name: fake)
    return fake


def _import(client, positions: list[dict]):
    return client.post("/api/portfolio/import", json={"positions": positions})


# ---------------------------------------------------------------------------
# Import: success / dedupe / validation -> 400
# ---------------------------------------------------------------------------

def test_import_success_then_dedupe_skips(client):
    payload = [
        {"source": "tg", "symbol": "AAPL", "entry_date": "2025-06-02",
         "confirm": 110.0, "invalid": 95.0, "note": "訊號A"},
        {"source": "tg", "symbol": "MSFT", "market": "us", "entry_date": "2025-06-02"},
    ]
    resp = _import(client, payload)
    assert resp.status_code == 200
    assert resp.json()["data"] == {"imported": 2, "skipped": 0}

    # Same source+symbol+entry_date again -> both skipped, nothing new.
    resp = _import(client, payload)
    assert resp.json()["data"] == {"imported": 0, "skipped": 2}

    data = client.get("/api/portfolio").json()["data"]
    assert data["summary"]["count"] == 2
    pos = data["positions"][0]
    # Not refreshed yet: prices and return stay null, status open.
    assert pos["status"] == "open"
    assert pos["entry_price"] is None
    assert pos["last_price"] is None
    assert pos["return_pct"] is None
    assert pos["confirm_touched"] is False
    assert data["refreshed_at"] is None


def test_import_duplicate_within_one_batch_is_skipped(client):
    same = {"source": "tg", "symbol": "AAPL", "entry_date": "2025-06-02"}
    resp = _import(client, [same, dict(same)])
    assert resp.json()["data"] == {"imported": 1, "skipped": 1}


def test_import_bad_market_returns_400(client):
    resp = _import(client, [{"source": "tg", "symbol": "AAPL",
                             "market": "jp", "entry_date": "2025-06-02"}])
    assert resp.status_code == 400
    body = resp.json()
    assert body["success"] is False
    assert body["error"]["code"] == "BAD_REQUEST"
    assert "market" in body["message"]


@pytest.mark.parametrize("bad_date", ["06/02/2025", "2025-6-2", "2025-13-01", "not-a-date"])
def test_import_bad_entry_date_returns_400(client, bad_date):
    resp = _import(client, [{"source": "tg", "symbol": "AAPL", "entry_date": bad_date}])
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "BAD_REQUEST"


def test_import_blank_source_or_symbol_returns_400(client):
    resp = _import(client, [{"source": "  ", "symbol": "AAPL", "entry_date": "2025-06-02"}])
    assert resp.status_code == 400
    resp = _import(client, [{"source": "tg", "symbol": "", "entry_date": "2025-06-02"}])
    assert resp.status_code == 400


# ---------------------------------------------------------------------------
# Refresh scenario (a): stop-loss hit -> stopped at the invalid price,
# SPY window frozen at exit_date. Exercised through the API.
# ---------------------------------------------------------------------------

def test_refresh_stop_hit_settles_at_invalid_and_freezes_spy(client, monkeypatch):
    _import(client, [{"source": "tg", "symbol": "AAPL", "entry_date": "2025-06-02",
                      "entry_price": 100.0, "confirm": 110.0, "invalid": 95.0}])
    fake = _use_provider(monkeypatch, {
        "SPY": _SPY_DF,
        "AAPL": _df([
            ("2025-06-02", 105.0, 99.0, 100.0),
            ("2025-06-03", 106.0, 98.0, 105.0),
            ("2025-06-04", 108.0, 94.0, 96.0),   # low 94 <= invalid 95 -> stop
            ("2025-06-05", 120.0, 96.0, 118.0),  # after the stop: ignored
        ]),
    })

    resp = client.post("/api/portfolio/refresh")
    assert resp.status_code == 200
    data = resp.json()["data"]
    assert data["refreshed_at"] is not None

    pos = data["positions"][0]
    assert pos["status"] == "stopped"
    assert pos["exit_date"] == "2025-06-04"
    assert pos["exit_price"] == 95.0
    assert pos["exit_reason"] == "invalid"
    assert pos["confirm_touched"] is False  # highs never reached 110 before the stop
    assert pos["return_pct"] == pytest.approx(-5.0)  # 95/100 - 1

    # SPY window frozen at exit_date's close (502), not the latest close (506).
    row = portfolio_repository.list_all()[0]
    assert row["spy_entry"] == 498.0
    assert row["spy_exit"] == 502.0

    # SPY was fetched together with the us batch.
    us_calls = [c for c in fake.calls if c[0] == "us"]
    assert us_calls and "SPY" in us_calls[0][1]

    # GET returns the same settled state.
    again = client.get("/api/portfolio").json()["data"]["positions"][0]
    assert again["status"] == "stopped"
    assert again["return_pct"] == pytest.approx(-5.0)


# ---------------------------------------------------------------------------
# Refresh scenario (b): confirm touched, no stop -> stays open, mark only.
# ---------------------------------------------------------------------------

def test_refresh_confirm_touch_marks_but_keeps_open(portfolio_db, monkeypatch):
    portfolio_service.import_positions([{
        "source": "tg", "symbol": "MSFT", "market": "us", "entry_date": "2025-06-02",
        "entry_price": 200.0, "confirm": 210.0, "invalid": 190.0,
    }])
    _use_provider(monkeypatch, {
        "SPY": _SPY_DF,
        "MSFT": _df([
            ("2025-06-02", 205.0, 198.0, 200.0),
            ("2025-06-03", 211.0, 195.0, 208.0),  # high 211 >= confirm 210 -> mark
            ("2025-06-04", 212.0, 200.0, 209.0),
        ]),
    })

    snap = portfolio_service.refresh()
    pos = snap["positions"][0]
    assert pos["status"] == "open"
    assert pos["confirm_touched"] is True
    assert pos["exit_date"] is None and pos["exit_price"] is None
    assert pos["last_price"] == 209.0
    assert pos["last_date"] == "2025-06-04"
    assert pos["return_pct"] == pytest.approx(4.5)  # 209/200 - 1

    # Open position: SPY window end is the latest SPY close.
    row = portfolio_repository.list_all()[0]
    assert row["spy_entry"] == 498.0
    assert row["spy_exit"] == 506.0


# ---------------------------------------------------------------------------
# Refresh scenario (c): same day touches both -> conservative stop wins.
# ---------------------------------------------------------------------------

def test_refresh_same_day_confirm_and_invalid_stops_conservatively(portfolio_db, monkeypatch):
    portfolio_service.import_positions([{
        "source": "tg", "symbol": "TSLA", "market": "us", "entry_date": "2025-06-02",
        "entry_price": 300.0, "confirm": 320.0, "invalid": 290.0,
    }])
    _use_provider(monkeypatch, {
        "SPY": _SPY_DF,
        "TSLA": _df([
            ("2025-06-02", 310.0, 295.0, 300.0),
            ("2025-06-03", 325.0, 285.0, 310.0),  # high >= confirm AND low <= invalid
        ]),
    })

    snap = portfolio_service.refresh()
    pos = snap["positions"][0]
    assert pos["status"] == "stopped"          # stop wins over the confirm touch
    assert pos["exit_date"] == "2025-06-03"
    assert pos["exit_price"] == 290.0
    assert pos["confirm_touched"] is True      # the touch is still recorded
    assert pos["return_pct"] == pytest.approx(-10.0 / 3)  # 290/300 - 1


# ---------------------------------------------------------------------------
# Entry-price backfill from the daily close (incl. date roll-forward).
# ---------------------------------------------------------------------------

def test_refresh_backfills_entry_price_from_entry_date_close(portfolio_db, monkeypatch):
    portfolio_service.import_positions([{
        "source": "tg", "symbol": "AMD", "market": "us", "entry_date": "2025-06-02",
    }])
    _use_provider(monkeypatch, {
        "SPY": _SPY_DF,
        "AMD": _df([
            ("2025-06-02", 101.0, 98.0, 100.0),
            ("2025-06-03", 103.0, 99.0, 102.0),
        ]),
    })

    pos = portfolio_service.refresh()["positions"][0]
    assert pos["entry_price"] == 100.0         # entry_date's own close
    assert pos["entry_date"] == "2025-06-02"   # unchanged
    assert pos["note"] is None                 # no shift -> no note
    assert pos["return_pct"] == pytest.approx(2.0)


def test_refresh_rolls_entry_forward_when_entry_date_has_no_bar(portfolio_db, monkeypatch):
    portfolio_service.import_positions([{
        "source": "tg", "symbol": "NVDA", "market": "us",
        "entry_date": "2025-06-01",  # Sunday: no bar that day
        "note": "原始備註",
    }])
    _use_provider(monkeypatch, {
        "SPY": _SPY_DF,
        "NVDA": _df([
            ("2025-06-02", 102.0, 98.0, 100.0),  # first trading day after entry
            ("2025-06-03", 106.0, 101.0, 104.0),
        ]),
    })

    pos = portfolio_service.refresh()["positions"][0]
    assert pos["entry_price"] == 100.0
    assert pos["entry_date"] == "2025-06-02"      # rewritten to the real entry day
    assert "原始備註" in pos["note"]               # original note preserved
    assert "順延至 2025-06-02" in pos["note"]      # shift is annotated
    assert pos["return_pct"] == pytest.approx(4.0)


# ---------------------------------------------------------------------------
# A symbol with no data is skipped without failing the batch.
# ---------------------------------------------------------------------------

def test_refresh_skips_symbol_without_data_but_updates_the_rest(portfolio_db, monkeypatch):
    portfolio_service.import_positions([
        {"source": "tg", "symbol": "GOOD", "market": "us",
         "entry_date": "2025-06-02", "entry_price": 100.0},
        {"source": "tg", "symbol": "NODATA", "market": "us",
         "entry_date": "2025-06-02", "note": "保持原狀"},
    ])
    _use_provider(monkeypatch, {
        "SPY": _SPY_DF,
        "GOOD": _df([("2025-06-02", 101.0, 99.0, 100.0), ("2025-06-03", 111.0, 104.0, 110.0)]),
        # "NODATA" intentionally absent -> provider returns None for it.
    })

    snap = portfolio_service.refresh()
    good = next(p for p in snap["positions"] if p["symbol"] == "GOOD")
    nodata = next(p for p in snap["positions"] if p["symbol"] == "NODATA")

    assert good["last_price"] == 110.0
    assert good["return_pct"] == pytest.approx(10.0)
    # Untouched: still open, nothing backfilled, note intact.
    assert nodata["status"] == "open"
    assert nodata["entry_price"] is None
    assert nodata["last_price"] is None
    assert nodata["return_pct"] is None
    assert nodata["note"] == "保持原狀"


# ---------------------------------------------------------------------------
# Summary math (hand-computed): equal-weight avg, win rate, vs SPY, by_source.
# ---------------------------------------------------------------------------

def test_snapshot_summary_numbers_are_hand_checked(portfolio_db):
    portfolio_service.import_positions([
        {"source": "tg", "symbol": "AAPL", "market": "us", "entry_date": "2025-06-02"},
        {"source": "tg", "symbol": "MSFT", "market": "us", "entry_date": "2025-06-02"},
        {"source": "xx", "symbol": "BTC-USD", "market": "crypto", "entry_date": "2025-06-02"},
        {"source": "xx", "symbol": "ETH-USD", "market": "crypto", "entry_date": "2025-06-02"},
    ])
    p1, p2, p3, p4 = [row["id"] for row in portfolio_repository.list_all()]

    # p1 (tg): stopped at 95 from 100 -> -5%; SPY 500 -> 505 -> +1%
    portfolio_repository.update_market_state(
        p1, entry_price=100.0, status="stopped", exit_date="2025-06-04",
        exit_price=95.0, exit_reason="invalid", spy_entry=500.0, spy_exit=505.0,
    )
    # p2 (tg): open, 200 -> 220 -> +10%; SPY 500 -> 510 -> +2%
    portfolio_repository.update_market_state(
        p2, entry_price=200.0, last_price=220.0, last_date="2025-06-06",
        spy_entry=500.0, spy_exit=510.0,
    )
    # p3 (xx): open, 50 -> 51 -> +2%; no SPY data stored
    portfolio_repository.update_market_state(
        p3, entry_price=50.0, last_price=51.0, last_date="2025-06-06",
    )
    # p4 (xx): never refreshed -> no return; excluded from averages/win rate.

    summary = portfolio_service.snapshot()["summary"]
    assert summary["count"] == 4
    assert summary["open"] == 3
    assert summary["stopped"] == 1
    # returns: [-5, +10, +2] -> mean 7/3; wins 2 of 3
    assert summary["avg_return_pct"] == pytest.approx(7.0 / 3)
    assert summary["win_rate_pct"] == pytest.approx(200.0 / 3)
    # SPY returns: [+1, +2] -> mean 1.5; vs_spy = 7/3 - 1.5
    assert summary["avg_spy_return_pct"] == pytest.approx(1.5)
    assert summary["vs_spy_pp"] == pytest.approx(7.0 / 3 - 1.5)

    tg, xx = summary["by_source"]
    assert tg == {"source": "tg", "count": 2,
                  "avg_return_pct": pytest.approx(2.5),      # (-5 + 10) / 2
                  "win_rate_pct": pytest.approx(50.0)}
    assert xx == {"source": "xx", "count": 2,
                  "avg_return_pct": pytest.approx(2.0),      # only p3 has a return
                  "win_rate_pct": pytest.approx(100.0)}


def test_snapshot_empty_portfolio_is_all_null(portfolio_db):
    snap = portfolio_service.snapshot()
    assert snap["positions"] == []
    assert snap["refreshed_at"] is None
    assert snap["summary"] == {
        "count": 0, "open": 0, "stopped": 0,
        "avg_return_pct": None, "win_rate_pct": None,
        "avg_spy_return_pct": None, "vs_spy_pp": None,
        "by_source": [],
    }


# ---------------------------------------------------------------------------
# DELETE: success and 404.
# ---------------------------------------------------------------------------

def test_delete_position_then_404_on_second_delete(client):
    _import(client, [{"source": "tg", "symbol": "AAPL", "entry_date": "2025-06-02"}])
    pid = client.get("/api/portfolio").json()["data"]["positions"][0]["id"]

    resp = client.delete(f"/api/portfolio/{pid}")
    assert resp.status_code == 200
    assert resp.json()["data"] == {"deleted": pid}
    assert client.get("/api/portfolio").json()["data"]["summary"]["count"] == 0

    resp = client.delete(f"/api/portfolio/{pid}")
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "NOT_FOUND"
