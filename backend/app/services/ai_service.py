"""AI analysis via the local `claude -p` CLI (headless mode).

Uses the existing Claude Code login — no API key, no separate billing.
- --system-prompt: replace the default system prompt with the strategy persona
- --tools "": disable all tools (pure text reasoning)
- --output-format json: get result text plus cost info
- market data is piped via stdin to avoid command-line length limits
"""
from __future__ import annotations

import json
import shutil
import subprocess

from app.core.config import BACKEND_DIR, get_settings


def _resolve_claude() -> str:
    cmd = get_settings().claude_command
    return shutil.which(cmd) or cmd


def analyze(system_prompt: str, user_prompt: str, model: str | None = None) -> dict:
    settings = get_settings()
    model = model or settings.default_model

    cmd = [
        _resolve_claude(),
        "-p",
        "--model", model,
        "--system-prompt", system_prompt,
        "--tools", "",
        "--output-format", "json",
        "--no-session-persistence",
    ]

    try:
        proc = subprocess.run(
            cmd,
            input=user_prompt,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=settings.analysis_timeout,
            cwd=str(BACKEND_DIR),
        )
    except FileNotFoundError as e:
        raise RuntimeError(
            "claude CLI not found. Ensure Claude Code is installed and on PATH, "
            "or set CLAUDE_COMMAND in .env to its absolute path."
        ) from e
    except subprocess.TimeoutExpired as e:
        raise RuntimeError(f"claude analysis timed out (>{settings.analysis_timeout}s)") from e

    if proc.returncode != 0:
        raise RuntimeError(
            f"claude CLI failed (code {proc.returncode}): {(proc.stderr or '').strip()}"
        )

    out = (proc.stdout or "").strip()
    try:
        data = json.loads(out)
    except json.JSONDecodeError:
        return {"result": out, "cost_usd": None, "model": model, "session_id": None}

    return {
        "result": data.get("result", ""),
        "cost_usd": data.get("total_cost_usd"),
        "model": model,
        "session_id": data.get("session_id"),
    }
