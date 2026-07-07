# invest-analyzer — Development Guide

## Doc Sync Rules

After a code change, update the matching doc:

| Changed area | Doc to update |
| ------------ | ------------- |
| `backend/` API / layering / conventions | `docs/architecture/backend-architecture.md` |
| `frontend/` structure / features | `docs/architecture/frontend-architecture.md` |
| Data flow / tech stack | `docs/architecture/system-overview.md` |
| Run / setup / scripts | `README.md` |

If no docs are affected, briefly say why.

## Core Rules

- Replies and documentation in Traditional Chinese; **code comments in English**.
- Code must be clean, readable, and easy to maintain. Readability is the priority.
- Keep the layering: API (routers) → services → repositories; DTOs in `schemas`,
  entities in `models`. Routers stay thin; business logic lives in services.
- Every endpoint returns the unified `ApiResponse` envelope; errors go through the
  handlers in `app/exceptions.py` (raise `NotFoundError` / `BadRequestError`).

## AI Backend

- The AI layer shells out to the local **`claude -p`** CLI (`app/services/ai_service.py`),
  using the existing Claude Code login — no API key, no per-call billing.
- Feed only the computed market brief to the model and require it to reason on the
  provided data (anti-hallucination). `cost_usd` is a reference figure only.
