"""One-off smoke flow for the paper-portfolio module (offline, temp DB).

Drives the real HTTP layer via TestClient with a fake provider:
import -> refresh -> snapshot, printing a compact summary of each step.
Deleted after the run; not part of the test suite.
"""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

import pandas as pd
from fastapi.testclient import TestClient

from app.core.config import Settings
from app.main import app
from app.repositories import portfolio_repository
from app.services import portfolio_service

# Isolated temp DB (never touches data/analyses.db).
db_path = Path(tempfile.mkdtemp()) / "smoke_portfolio.db"
portfolio_repository.get_settings = lambda: Settings(db_path=str(db_path))
portfolio_repository.init_db()


def _df(rows):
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


class FakeProvider:
    name = "fake"

    def is_ready(self):
        return True

    def fetch_all(self, market, symbols, period_days, interval):
        frames = {
            "SPY": _df([
                ("2025-06-02", 500.0, 495.0, 498.0),
                ("2025-06-03", 502.0, 497.0, 500.0),
                ("2025-06-04", 504.0, 499.0, 502.0),
                ("2025-06-05", 506.0, 501.0, 504.0),
            ]),
            "AAPL": _df([                                  # stop-hit scenario
                ("2025-06-02", 105.0, 99.0, 100.0),
                ("2025-06-03", 106.0, 98.0, 105.0),
                ("2025-06-04", 108.0, 94.0, 96.0),
            ]),
            "MSFT": _df([                                  # confirm-touch, stays open
                ("2025-06-02", 205.0, 198.0, 200.0),
                ("2025-06-03", 211.0, 195.0, 208.0),
                ("2025-06-04", 212.0, 200.0, 209.0),
            ]),
            "BTC-USD": _df([                               # entry backfill (no entry_price)
                ("2025-06-02", 71000.0, 69000.0, 70000.0),
                ("2025-06-03", 74000.0, 70500.0, 73500.0),
                ("2025-06-04", 75000.0, 72000.0, 74200.0),
            ]),
        }
        print(f"  fetch_all(market={market!r}, symbols={sorted(symbols)}, "
              f"period_days={period_days}, interval={interval!r})")
        return {s: frames.get(s) for s in symbols}


portfolio_service.providers.get_provider = lambda name: FakeProvider()

client = TestClient(app)

print("== 1) POST /api/portfolio/import ==")
resp = client.post("/api/portfolio/import", json={"positions": [
    {"source": "tg頻道", "symbol": "AAPL", "market": "us", "entry_date": "2025-06-02",
     "entry_price": 100.0, "confirm": 110.0, "invalid": 95.0},
    {"source": "tg頻道", "symbol": "MSFT", "market": "us", "entry_date": "2025-06-02",
     "entry_price": 200.0, "confirm": 210.0, "invalid": 190.0},
    {"source": "推特", "symbol": "BTC-USD", "market": "crypto", "entry_date": "2025-06-01"},
]})
print(f"  status={resp.status_code} data={resp.json()['data']}")

print("== 1b) duplicate import (dedupe) ==")
resp = client.post("/api/portfolio/import", json={"positions": [
    {"source": "tg頻道", "symbol": "AAPL", "market": "us", "entry_date": "2025-06-02"},
]})
print(f"  status={resp.status_code} data={resp.json()['data']}")

print("== 2) POST /api/portfolio/refresh (fake provider) ==")
resp = client.post("/api/portfolio/refresh")
data = resp.json()["data"]
print(f"  status={resp.status_code} refreshed_at={data['refreshed_at']}")

print("== 3) GET /api/portfolio ==")
resp = client.get("/api/portfolio")
data = resp.json()["data"]
print("  summary:", json.dumps(data["summary"], ensure_ascii=False))
for p in data["positions"]:
    print(f"  #{p['id']} {p['source']}/{p['symbol']} {p['status']:7s} "
          f"entry={p['entry_date']}@{p['entry_price']} confirm_touched={p['confirm_touched']} "
          f"exit={p['exit_date']}@{p['exit_price']}({p['exit_reason']}) "
          f"last={p['last_date']}@{p['last_price']} return={p['return_pct']} note={p['note']!r}")

print("== 4) DELETE /api/portfolio/{id} ==")
pid = data["positions"][0]["id"]
resp = client.delete(f"/api/portfolio/{pid}")
print(f"  delete #{pid}: status={resp.status_code} data={resp.json()['data']}")
resp = client.delete(f"/api/portfolio/{pid}")
print(f"  delete #{pid} again: status={resp.status_code} error={resp.json()['error']['code']}")

print("SMOKE OK")
