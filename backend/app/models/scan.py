"""Scan entity: one run of the VCP screen (one vcp_scans row)."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class ScanRecord:
    id: int
    created_at: str
    status: str  # running | succeeded | failed
    progress: Optional[str] = None  # what a running scan is doing, for display
    error: Optional[str] = None
    finished_at: Optional[str] = None
    as_of: Optional[str] = None  # the trading day the screen judged
    universe_size: Optional[int] = None
    setups_json: Optional[str] = None  # list of schemas.response.VcpCandidate
