# invest-analyzer

定時抓取**美股 / 加密貨幣 / 台股**資料,套上不同策略的 system prompt,透過本地
**`claude -p`** 進行 AI 分析,並用 React 儀表板呈現。另內建**模擬倉(paper
portfolio)**:匯入訊號部位後以日 K 自動結算停損、計算報酬,並與同窗口 SPY 基準比較。

> 走你現有的 Claude Code 登入(`claude -p`),**不需要 API key、也不另外計費**。

## 技術棧

| 層級 | 技術 |
| ---- | ---- |
| 前端 | React 19 + TypeScript + Vite + Tailwind CSS |
| 後端 | FastAPI + Python 3.12 + APScheduler + SQLite |
| 資料 | yfinance(預設)/ Alpaca / FMP,可切換 |
| AI   | 本地 `claude -p`(headless)|

## 目錄結構

```
invest-analyzer/
├── prompts/    # 策略 system prompt(一個 .md = 一個策略,丟檔即用)
├── frontend/   # React(components / features / pages / layouts / router / services / ...)
├── backend/    # FastAPI(api / services / repositories / models / schemas / core / exceptions)
├── docs/
│   ├── architecture/   # 系統設計文件
│   └── reference/      # 給人看的參考文檔(方法論、學習筆記、實驗紀錄)
├── api-test/   # HTTP 測試檔(VS Code REST Client)
└── scripts/    # dev 啟動腳本
```

## 快速開始

先複製環境變數:`cp .env.example .env`(全部留預設即可在本機跑)。若要切換資料
來源,設定 `.env` 的 `DATA_PROVIDER`(`yfinance` / `alpaca` / `fmp`)及對應金鑰
(`ALPACA_API_KEY`/`ALPACA_SECRET_KEY`/`FMP_API_KEY`)。

**一鍵啟動(同一個視窗,Ctrl+C 一次停掉前後端):**

```powershell
./scripts/dev.ps1
```

**或手動開兩個終端機:**

```powershell
# 終端機 1 — 後端
cd backend
python -m venv .venv ; .\.venv\Scripts\Activate.ps1 ; pip install -r requirements.txt
python run.py

# 終端機 2 — 前端
cd frontend
npm install
npm run dev
```

- 儀表板:http://localhost:5173
- API 文件(Swagger):http://127.0.0.1:8000/docs
- 前端開發時透過 Vite proxy 將 `/api` 轉發到後端(同源,免 CORS)。
- **埠被占用時**:在 `.env` 改 `API_PORT`(前端 proxy 會自動跟隨,兩邊只改這一處);
  5173 被占時 Vite 會自動跳號,以啟動訊息印出的網址為準。

**跑後端測試:**

```powershell
cd backend
.\.venv\Scripts\pip install -r requirements-dev.txt
.\.venv\Scripts\pytest
```

## 文件

- [系統總覽](docs/architecture/system-overview.md)
- [後端架構](docs/architecture/backend-architecture.md)
- [前端架構](docs/architecture/frontend-architecture.md)

## 階段二(預告)

更穩的資料來源(Finnhub / 交易所 API / FinMind)、回測、通知推播、價格圖表(lightweight-charts)。

> ⚠️ 本工具為個人研究輔助,**不構成投資建議**。
