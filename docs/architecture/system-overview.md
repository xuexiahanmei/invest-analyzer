# System Overview

## 資料流

```
排程 / 手動觸發
   │
   ▼
yfinance 抓 OHLCV ──► 計算指標(SMA / RSI)──► 整理成文字 brief
   │
   ▼
載入策略 system prompt(prompts/*.md)
   │
   ▼
claude -p（headless，本機登入）──► AI 分析報告(markdown)
   │
   ▼
SQLite 存檔 ──► FastAPI(/api,統一 ApiResponse)──► React 儀表板
```

## 技術棧

| 層級 | 技術 |
| ---- | ---- |
| 前端 | React 19 + TypeScript + Vite + Tailwind CSS 4 + React Router |
| 後端 | FastAPI + Python 3.12 + APScheduler + SQLite |
| 資料 | yfinance(階段一;階段二換 Finnhub / 交易所 API / FinMind) |
| AI   | 本地 `claude -p`(不需 API key) |

## Monorepo

- `frontend/` 與 `backend/` 並列;開發時前端 Vite proxy 將 `/api` 轉發到後端(同源)。
- 前後端共用根目錄 `.env`(前端只讀 `VITE_` 前綴)。

## 設計重點

- **防幻覺**:只把算好的數據 brief 餵給模型,要求只根據提供數據推理。
- **策略 = system prompt**:新增策略只要在 `backend/prompts/` 放一個 `.md`。
- **定時可調**:`backend/config/schedule.yaml`(recurring + special_events),改完打
  `POST /api/jobs/reload` 即生效。
