"""Strategy layer: each strategy is a .md file under prompts/ (its system prompt)."""
from __future__ import annotations

from pathlib import Path

from app.core.config import PROMPTS_DIR


def strategy_path(name: str) -> Path:
    path = PROMPTS_DIR / f"{name}.md"
    if not path.exists():
        available = ", ".join(list_strategies()) or "(none)"
        raise FileNotFoundError(f"找不到策略 '{name}'。可用策略:{available}")
    return path


def list_strategies() -> list[str]:
    return sorted(p.stem for p in PROMPTS_DIR.glob("*.md"))
