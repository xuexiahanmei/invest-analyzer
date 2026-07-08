# Frontend Architecture

## 技術棧

| 項目 | 版本 |
| ---- | ---- |
| 框架 | React 19 |
| 語言 | TypeScript |
| 建構 | Vite |
| 樣式 | Tailwind CSS 4 |
| 路由 | React Router |
| Markdown | react-markdown + remark-gfm |

## 專案結構

```
src/
├── components/        # 共用元件(Badge, Loading)+ index.ts
├── features/
│   └── analysis/      # 分析功能:ControlPanel / ResultView / HistoryList / JobsPanel
├── pages/
│   └── Dashboard/     # 組合 analysis feature 的頁面
├── layouts/
│   └── MainLayout     # 頁首 + Outlet
├── router/            # createBrowserRouter 路由設定
├── services/          # API service 層:analysisService / metaService
├── constants/         # apiPaths
├── types/             # analysis / page 型別
└── utils/             # request(fetch 封裝)
```

## 關鍵模式

### HTTP 請求

統一透過 `utils/request.ts`:自動拆 `ApiResponse` 信封(回傳 `data`,`success=false`
時 throw),支援 timeout。`POST /api/analyze` 改為 202 立即回應(`status: "running"`),
實際結果改由 `analysisService.pollUntilDone()` 以 2.5s 間隔輪詢 `GET /api/analyses/{id}`,
最長輪詢 240s(對齊後端逾時並留緩衝)。

```typescript
import { get, post } from '@/utils/request'
const data = await get<StrategyList>('/api/strategies')
```

### Service 層

每個後端領域對應一個 service(`services/analysisService.ts`、`metaService.ts`),
頁面只呼叫 service,不直接碰 `request`。

### 資料來源切換

`ControlPanel` 在「模型」旁提供「資料來源」下拉,選項來自 `RootInfo.data_providers`
(未選 = 走後端 `default_data_provider`);`ready === false`(未設金鑰)或
`markets` 不含目前選定市場的選項會反灰,並隨市場切換即時重新計算。

### 路徑別名 / Proxy

- `@` → `src`(`vite.config.ts` + `tsconfig.app.json` 的 `paths`)。
- 開發時 `/api` 由 Vite proxy 轉發到後端(同源,免 CORS);也可用 `VITE_API_BASE_URL`
  指向遠端 API。

### 型別

- API 型別在 `types/analysis.ts`;分頁共用 `types/page.ts` 的 `PageResult<T>`(對應後端
  `PageResponse<T>`)。
