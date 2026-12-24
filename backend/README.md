# Backend (FastAPI)

定時抓三市場資料 → 套策略 system prompt → 本地 `claude -p` 分析 → 存 SQLite。

## 分層

```
app/
├── api/routers/      # REST 端點(controller):meta / analysis / jobs / portfolio / backtest / market / trade_plan / scan
├── services/         # 業務邏輯:analysis(編排)/ market / strategy / ai(claude -p)/ trade_plan / portfolio / schedule / scan / backtest …
├── repositories/     # 資料存取(SQLite):analysis / trade_plan / portfolio / schedule / scan
├── models/           # 實體(entity,dataclass)
├── schemas/          # DTO:request / response / schedule / common(ApiResponse, PageResponse)
├── core/             # config(設定)+ scheduler(每 20 秒檢查一次有沒有到期的排程)
├── exceptions.py     # 自訂例外 + 全域處理器(統一 ApiResponse 錯誤格式)
└── main.py           # app factory:掛 /api、CORS、例外處理、lifespan
```

> 對照範本(Spring Boot)的務實調整:Python 不做 service interface/impl 拆分;
> 不需要 MapStruct mapper(Pydantic 直接轉換);raw SQLite 取代 JPA。

## 執行

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python run.py
```

- API 全部掛在 `/api` 前綴;互動文件:http://127.0.0.1:8000/docs
- 統一回應格式:`{ success, message, data, error, timestamp }`
- 歷史回測(指令列):`python backtest.py SPY`,用法見根目錄 README;模組在 `app/services/backtest/`。

## 設定

- 環境變數讀**專案根目錄** `.env`(見 `.env.example`):`CLAUDE_COMMAND`、`DEFAULT_MODEL`、`ANALYSIS_TIMEOUT`、`API_PORT`、`DB_PATH`。
- 領域設定(YAML)在 `config/`:`watchlist.yaml`(各市場標的)、`schedule.yaml`(預設排程,只在第一次啟動時
  匯入資料庫,之後在網頁的「排程」頁設定)。
- 策略 system prompt 在 `prompts/*.md`。
