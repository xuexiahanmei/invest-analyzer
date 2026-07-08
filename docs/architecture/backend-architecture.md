# Backend Architecture

## 分層

```
backend/app/
├── api/routers/      # controller:REST 端點(meta / analysis / jobs)
├── services/         # 業務邏輯:analysis(編排)/ market / strategy / ai(claude -p)
├── repositories/     # 資料存取:analysis_repository(SQLite)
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

`POST /api/analyze` 會驗證輸入:`model` 需在 `settings.allowed_models` 內(否則 400)、`interval` 限定白名單 `1m/2m/5m/15m/30m/60m/90m/1h/1d/5d/1wk/1mo`、`symbols` 至多 20 檔。所有驗證都在建立任何資料列**之前**執行,失敗不會留下殭屍紀錄。

`POST /api/analyze` 立即回傳 `status="running"`(`result` 為空字串、`cost_usd` 為 `null`),實際的市場數據抓取與 AI 分析在背景執行緒進行;呼叫端輪詢 `GET /api/analyses/{id}` 直到 `status` 變成 `succeeded`(`result`/`cost_usd` 已填入)或 `failed`(`error` 為錯誤訊息)。排程器(`scheduler.py`)則呼叫同步版本 `analysis_service.run_blocking(...)`,等待分析完成後才回傳。

`analyses` 表新增 `status`(`running` / `succeeded` / `failed`)與 `error` 兩欄;`init_db()` 會用 `PRAGMA table_info` 偵測舊資料庫並自動 `ALTER TABLE` 補欄位(舊資料視為 `succeeded`)。伺服器啟動時(`main.py` lifespan)會呼叫 `fail_stale_running()`,把上次異常關閉時遺留的 `running` 列清成 `failed`,避免前端永遠看到轉圈。

## 設定

- 環境變數讀根目錄 `.env`(pydantic-settings):`CLAUDE_COMMAND`、`DEFAULT_MODEL`、
  `ANALYSIS_TIMEOUT`、`API_HOST/API_PORT`、`DB_PATH`。
- 領域 YAML 在 `backend/config/`:`watchlist.yaml`、`schedule.yaml`。
- 策略 prompt 在 `backend/prompts/*.md`。

## 排程

`core/scheduler.py`(APScheduler)依 `schedule.yaml` 註冊 `recurring`(cron /
interval)與 `special_events`(一次性,如非農)。`POST /api/jobs/reload` 可熱重載。
cron 類型可為每筆設定 `timezone`(IANA 名稱),未設定則用本機時區。

## 測試

測試位於 `backend/tests`(pytest),涵蓋 repository 的 schema migration / CRUD、
market_service 的指標計算(離線,不連網),以及 API 的驗證錯誤與非同步
啟動→輪詢流程(monkeypatch 掉 AI 與市場資料,不呼叫真的 claude CLI 或 yfinance)。
