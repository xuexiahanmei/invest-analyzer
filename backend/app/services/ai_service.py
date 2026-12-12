"""AI analysis via the local `claude -p` CLI (headless mode).

Uses the existing Claude Code login — no API key, no separate billing.
- --system-prompt-file: pass the strategy persona as a file path instead of an
  inline string, avoiding command-line length limits and shell-escaping issues
- --tools "": disable all tools (pure text reasoning)
- --output-format json: get result text plus cost info
- --json-schema (optional): the CLI validates the answer against the schema and
  returns it parsed as `structured_output`, so callers that need fields (the
  trade plan) never have to scrape JSON out of prose
- market data is piped via stdin to avoid command-line length limits
- the subprocess cwd is a neutral temp directory (not the repo) so claude -p
  does not walk up the tree and pick up the project's CLAUDE.md as extra context
"""
from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from pathlib import Path

from app.core.config import get_settings
from app.exceptions import UpstreamError


def _resolve_claude() -> str:
    cmd = get_settings().claude_command
    return shutil.which(cmd) or cmd


def analyze(
    system_prompt_file: Path,
    user_prompt: str,
    model: str | None = None,
    json_schema: dict | None = None,
) -> dict:
    """Run one headless analysis.

    Returns result (text), cost_usd, model, session_id, and structured: the
    parsed answer when json_schema was given, otherwise None.
    """
    settings = get_settings()
    model = model or settings.default_model

    cmd = [
        _resolve_claude(),
        "-p",
        "--model", model,
        "--system-prompt-file", str(system_prompt_file),
        "--tools", "",
        "--output-format", "json",
        "--no-session-persistence",
    ]
    if json_schema is not None:
        # ASCII-only JSON keeps the argument free of encoding issues on Windows.
        cmd += ["--json-schema", json.dumps(json_schema, separators=(",", ":"))]

    try:
        proc = subprocess.run(
            cmd,
            input=user_prompt,
            capture_output=True,
            text=True,
            encoding="utf-8",
            timeout=settings.analysis_timeout,
            # Run outside the repo so claude -p does not pick up the project's CLAUDE.md as context.
            cwd=tempfile.gettempdir(),
        )
    except FileNotFoundError as e:
        raise UpstreamError(
            "找不到 claude CLI。請確認 Claude Code 已安裝且在 PATH 上,或在 .env 設定 CLAUDE_COMMAND 為絕對路徑。"
        ) from e
    except subprocess.TimeoutExpired as e:
        raise UpstreamError(
            f"claude 分析超時(超過 {settings.analysis_timeout} 秒)。可在 .env 調高 ANALYSIS_TIMEOUT。"
        ) from e

    if proc.returncode != 0:
        stderr = (proc.stderr or "").strip()[:300] or "(無錯誤輸出)"
        raise UpstreamError(f"claude CLI 執行失敗(exit {proc.returncode}):{stderr}")

    out = (proc.stdout or "").strip()
    try:
        data = json.loads(out)
    except json.JSONDecodeError:
        return {"result": out, "cost_usd": None, "model": model, "session_id": None, "structured": None}

    return {
        "result": data.get("result", ""),
        "cost_usd": data.get("total_cost_usd"),
        "model": model,
        "session_id": data.get("session_id"),
        "structured": data.get("structured_output"),
    }
