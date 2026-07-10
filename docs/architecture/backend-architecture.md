# Backend Architecture

## 分層

```
backend/app/
├── api/routers/      # controller:REST 端點(meta / analysis / jobs / portfolio)
├── services/         # 業務邏輯:analysis(編排)/ market / strategy / ai(claude -p)/ portfolio(模擬倉)
│   └── providers/    # 可切換資料來源:yfinance / alpaca / fmp(見下方一節)
├── repositories/     # 資料存取:analysis_repository / portfolio_repository(SQLite)
├── models/           # entity:Analysis(dataclass)
├── schemas/          # DTO:request / response / common(ApiResponse, PageResponse)
├── core/             # config(設定)+ scheduler(APScheduler)
├── exceptions.py     # 自訂例外 + 全域處理器
└── main.py           # app factory:掛 /api、CORS、例外處理、lifespan
```

依賴方向:`api → services → repositories`。routers 保持輕薄,業務邏輯都在 services。

## 對照範本(Spring Boot)的調整

| 範本(Java) | 本專案(Python) | 原因 |
| ------------ | --------------- | ---- |
| `controller/` | `api/routers/` | FastAPI APIRouter |
| `service/` + `service/impl/` | `services/`(單層) | Python 不需 interface/impl |
| `repository/`(JPA) | `repositories/`(raw SQLite) | 輕量、無 ORM |
| `entity/`(JPA Entity) | `models/`(dataclass) | — |
| `dto/request`,`dto/response` | `schemas/request`,`schemas/response` | Pydantic |
| `mapper/`(MapStruct) | (無) | Pydantic 直接轉換 |
| `GlobalExceptionHandler` | `exceptions.py` 的 handlers | — |

## 統一響應格式

所有端點回傳 `ApiResponse`:

```json
{ "success": true, "message": "操作成功", "data": { }, "error": null, "timestamp": "..." }
```

錯誤(由 `app/exceptions.py` 的處理器產生):

```json
{ "success": false, "message": "找不到該分析紀錄", "error": { "code": "NOT_FOUND", "details": "..." } }
```

| 例外 | HTTP |
| ---- | ---- |
| `NotFoundError` | 404 |
| `BadRequestError` | 400 |
| `UpstreamError` | 502 |
| `RequestValidationError` | 400(VALIDATION_ERROR) |
| 其他 | 500 |

`UpstreamError` 代表 claude CLI 呼叫失敗或逾時(找不到指令、執行失敗、逾時皆屬此類),錯誤碼為 `UPSTREAM_ERROR`,`message` 含 stderr 摘要。

## API 端點(掛在 `/api`)

| Method | Endpoint | 描述 |
| ------ | -------- | ---- |
| GET | `/api/` | 服務資訊(版本、策略、市場) |
| GET | `/api/strategies` | 策略清單 |
| GET | `/api/watchlist` | 各市場標的 |
| POST | `/api/analyze` | 啟動分析(非同步,202;輪詢 GET /api/analyses/{id}) |
| GET | `/api/analyses` | 歷史清單 |
| GET | `/api/analyses/{id}` | 單筆完整內容 |
| GET | `/api/jobs` | 排程工作與下次執行時間 |
| POST | `/api/jobs/reload` | 重新載入 schedule.yaml |
| POST | `/api/portfolio/import` | 匯入模擬倉部位(重複 source+symbol+entry_date 跳過) |
| POST | `/api/portfolio/refresh` | 抓最新行情、結算停損、更新市值(回傳快照含 refreshed_at) |
| GET | `/api/portfolio` | 模擬倉快照(summary + positions + refreshed_at) |
| DELETE | `/api/portfolio/{position_id}` | 刪除部位(不存在回 404) |

`POST /api/analyze` 會驗證輸入:`model` 需在 `settings.allowed_models` 內(否則 400)、`interval` 限定白名單 `1m/2m/5m/15m/30m/60m/90m/1h/1d/5d/1wk/1mo`、`symbols` 至多 20 檔。所有驗證都在建立任何資料列**之前**執行,失敗不會留下殭屍紀錄。

`POST /api/analyze` 立即回傳 `status="running"`(`result` 為空字串、`cost_usd` 為 `null`),實際的市場數據抓取與 AI 分析在背景執行緒進行;呼叫端輪詢 `GET /api/analyses/{id}` 直到 `status` 變成 `succeeded`(`result`/`cost_usd` 已填入)或 `failed`(`error` 為錯誤訊息)。排程器(`scheduler.py`)則呼叫同步版本 `analysis_service.run_blocking(...)`,等待分析完成後才回傳。

`analyses` 表新增 `status`(`running` / `succeeded` / `failed`)與 `error` 兩欄;`init_db()` 會用 `PRAGMA table_info` 偵測舊資料庫並自動 `ALTER TABLE` 補欄位(舊資料視為 `succeeded`)。伺服器啟動時(`main.py` lifespan)會呼叫 `fail_stale_running()`,把上次異常關閉時遺留的 `running` 列清成 `failed`,避免前端永遠看到轉圈。

## 資料來源(Providers)

`services/providers/` 是可切換的市場數據後端:`yfinance`(預設,免金鑰)、
`alpaca`(需金鑰,美股+加密)、`fmp`(需金鑰,美股+加密)。三者都實作
`providers/base.py` 的 `Provider`(ABC):

- 類別屬性:`name`、`label`(顯示名,可含中文)、`supported_markets`、
  `supported_intervals`。
- `is_ready() -> bool`:金鑰是否已設定(yfinance 恆 `True`)。
- `fetch_all(market, symbols, period_days, interval) -> dict[str, DataFrame | None]`:
  回傳一律標準化為 `Open/High/Low/Close/Volume` 欄位、依時間遞增排序;單一標的
  抓不到資料以 `None` 表示,不影響同批次其他標的。

`providers/__init__.py` 維護 `PROVIDERS` registry,提供 `get_provider(name)`
(未知名稱回傳 `None`)與 `providers_info()`(給 `GET /api/` 用)。
`market_service.build_market_brief(..., provider=...)` 只呼叫
`provider.fetch_all(...)`,不知道背後是哪個來源;brief 標題行會標註
`來源={provider.name}`。

`analysis_service._resolve_provider` 依序驗證(全部失敗回 400
`BadRequestError`,訊息可讀):

1. 來源名稱是否存在(未知則列出可用來源)。
2. 來源是否就緒(`is_ready()`;未設金鑰則指出對應 `.env` 欄位,如
   `ALPACA_API_KEY`/`ALPACA_SECRET_KEY`、`FMP_API_KEY`)。
3. 來源是否支援該市場(列出支援市場)。
4. 來源是否支援該 interval(列出支援值)。

對應的請求/回應欄位:

- `POST /api/analyze` 新增選填欄位 `data_source`(不填則用 `.env` 的
  `DATA_PROVIDER`);`AnalysisResponse` / `AnalysisListItem` 都會回傳實際解析
  後使用的 `data_source`。
- `GET /api/` 的 `RootInfo` 新增 `data_providers`(每個來源的
  `name`/`label`/`ready`/`markets`)與 `default_data_provider`。
- `schedule.yaml` 每筆 job 可選填 `data_source`,不填則同樣落回
  `.env` 的 `DATA_PROVIDER`。

## 模擬倉(Paper Portfolio)

`portfolio_repository`(SQLite `positions` 表)+ `portfolio_service` + `/api/portfolio*` 端點,用來追蹤各訊號來源的模擬績效。規則:

- 進場以 entry_date 收盤價計;缺 entry_price 時 refresh 會從日 K 補(當日無資料則順延至下一交易日收盤,實際日期寫回 entry_date 並在 note 附註)。
- entry_date **之後**任一交易日最低 ≤ invalid 即停損(`status='stopped'`、`exit_price=invalid`;同日又觸 confirm 也從嚴計停損);任一日最高 ≥ confirm 僅標記 `confirm_touched`,不出場。invalid 為 null 的部位永不停損。
- 每部位以同窗口 SPY 報酬為基準(`spy_entry`/`spy_exit`;停損部位的 SPY 窗口凍結在 exit_date),summary 回傳等權 `avg_return_pct`、`win_rate_pct`、`avg_spy_return_pct`、`vs_spy_pp` 與 `by_source` 分組統計。

refresh 的行情來源沿用 `.env` 的 `DATA_PROVIDER`(依 market 分組各抓一次日 K,SPY 併入 us 批次);單一標的抓不到資料只跳過該部位,不影響整批。

## 設定

- 環境變數讀根目錄 `.env`(pydantic-settings):`CLAUDE_COMMAND`、`DEFAULT_MODEL`、
  `ANALYSIS_TIMEOUT`、`API_HOST/API_PORT`、`DB_PATH`、`DATA_PROVIDER`、
  `ALPACA_API_KEY`/`ALPACA_SECRET_KEY`/`ALPACA_FEED`、`FMP_API_KEY`。
- 領域 YAML 在 `backend/config/`:`watchlist.yaml`、`schedule.yaml`。
- 策略 prompt 在 `backend/prompts/*.md`。

## 排程

`core/scheduler.py`(APScheduler)依 `schedule.yaml` 註冊 `recurring`(cron /
interval)與 `special_events`(一次性,如非農)。`POST /api/jobs/reload` 可熱重載。
cron 類型可為每筆設定 `timezone`(IANA 名稱),未設定則用本機時區。

## 測試

測試位於 `backend/tests`(pytest),涵蓋 repository 的 schema migration / CRUD、
market_service 的指標計算(離線,不連網),API 的驗證錯誤與非同步
啟動→輪詢流程,以及模擬倉的匯入/停損結算/summary 計算(monkeypatch 掉 AI 與
市場資料,不呼叫真的 claude CLI 或 yfinance)。
