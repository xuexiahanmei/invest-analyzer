# invest-analyzer — Development Guide

See [CLAUDE.md](CLAUDE.md). Summary:

- Replies and documentation in Traditional Chinese; code comments in English.
- Keep the backend layering (API → services → repositories; schemas / models).
- Every endpoint returns the unified `ApiResponse`; raise domain errors from
  `app/exceptions.py`.
- AI runs via the local `claude -p` CLI (no API key). Update `docs/architecture/`
  after relevant code changes.
