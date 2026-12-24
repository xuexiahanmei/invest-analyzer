# invest-analyzer

定時抓取**美股 / 加密貨幣 / 台股**資料(K 線、財報日、總經事件、台股籌碼),套上不同策略的
system prompt,透過本地 **`claude -p`** 進行 AI 分析,並用 React 儀表板呈現:

- **AI 交易計畫**:針對單一標的給出方向、進場、停損、兩段停利與關鍵價位,畫在 K 線上,並由程式計算
  風險 %、報酬風險比與部位大小(依資金和每筆願意虧的 % 算出該買幾股)。
- **計畫成績**:用每份計畫之後的 K 線判斷它先碰到停損還是停利,依策略 × 模型統計勝率與平均 R。
- **選股掃描**:掃過全部美股,列出正在做 VCP(波動收縮)整理的強勢股與突破紀錄,不用 AI。
- **模擬倉(paper portfolio)**:從計畫、突破紀錄或手動加入部位(做多或做空),以日 K 自動結算
  停損與停利、計算報酬,並與同窗口 SPY 基準比較。
- **排程**:在網頁上設定什麼時候跑什麼;後端沒開而錯過的,下次啟動會補跑。

> 走你現有的 Claude Code 登入(`claude -p`),**不需要 API key、也不另外計費**。

## 技術棧

| 層級 | 技術 |
| ---- | ---- |
| 前端 | React 19 + TypeScript + Vite + Tailwind CSS + lightweight-charts |
| 後端 | FastAPI + Python 3.12 + SQLite |
| 資料 | yfinance(預設)/ Alpaca / FMP / FinMind(台股、籌碼),可切換 |
| AI   | 本地 `claude -p`(headless)|

## 目錄結構

```
invest-analyzer/
├── prompts/    # 策略 system prompt(一個 .md = 一個策略,丟檔即用)
├── frontend/   # React(components / features / pages / layouts / router / services / ...)
├── backend/    # FastAPI(api / services / repositories / models / schemas / core / exceptions)
├── docs/       # 只留本機,不進 git(見下方「文件」)
│   ├── architecture/   # 系統設計文件
│   ├── reference/      # 給人看的參考文檔(方法論、學習筆記、實驗紀錄)
│   └── sources/        # 書籍/小說原文
├── api-test/   # HTTP 測試檔(VS Code REST Client)
└── scripts/    # dev 啟動腳本
```

## 快速開始

先複製環境變數:`cp .env.example .env`(全部留預設即可在本機跑)。若要切換資料
來源,設定 `.env` 的 `DATA_PROVIDER`(`yfinance` / `alpaca` / `fmp` / `finmind`)及對應金鑰
(`ALPACA_API_KEY`/`ALPACA_SECRET_KEY`/`FMP_API_KEY`)。`finmind` 只有台股日線,免金鑰
(每小時 300 次);到 finmindtrade.com 註冊後設 `FINMIND_TOKEN` 可提高到 600 次。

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

- 儀表板:http://localhost:5173(另有「交易計畫」「計畫成績」「選股掃描」「模擬倉」「回測」與「排程」頁;
  交易計畫頁在 K 線上畫出 AI 的進場 / 停損 / 停利與關鍵價位,回測頁畫 K 線、買賣點與權益曲線,都用
  lightweight-charts;計畫成績頁按「更新成績」就會評估所有還沒結束的計畫)
- API 文件(Swagger):http://127.0.0.1:8000/docs
- 前端開發時透過 Vite proxy 將 `/api` 轉發到後端(同源,免 CORS)。
- **埠被占用時**:在 `.env` 改 `API_PORT`(前端 proxy 會自動跟隨,兩邊只改這一處);
  5173 被占時 Vite 會自動跳號,以啟動訊息印出的網址為準。

**設定排程:**

在「排程」頁新增、修改、停用或刪除,存檔就生效。時間可以選每週固定幾天的某個時刻(可選時區,夏冬令
自動換算)、每 N 小時、或指定時間跑一次;能排的工作有 AI 分析、AI 交易計畫、更新模擬倉報價、更新計畫成績、
VCP 選股掃描。

- 第一次啟動會匯入 `backend/config/schedule.yaml` 裡的四個預設排程(美股、加密貨幣、台股的 AI 分析,以及
  VCP 選股掃描),全部啟用。之後排程存在資料庫,改這個檔不會生效。
- 後端開著才會執行。時間到了但後端沒開(或電腦在睡眠),下次啟動約一分鐘後會補跑最近的一次;不想補跑
  可以在各排程裡關掉。
- AI 分析用的是你的 Claude 訂閱額度,不需要的排程請停用。
- VCP 掃描約 3 分鐘,會對 Yahoo 發出五千多次查詢。掃描期間和結束後約 5 分鐘內,Yahoo 可能拒絕財報日與
  經濟日曆的查詢(AI 分析會註明查不到)。所以同時到期的工作依序執行,掃描排最後。

**跑歷史回測(指令列):**

用歷史日線回測規則策略,輸出勝率、每筆期望值與信賴區間、最大回撤、逐年報酬,並和同期
買進持有比較。內建策略:`trend_200ma`(200 日均線趨勢,預設)、`breakout`(55 日突破)、
`volume_breakout`(55 日放量突破)、`foreign_buying` / `trust_buying`(外資 / 投信連買,
只有台股)。

```powershell
cd backend
.\.venv\Scripts\python backtest.py SPY                          # 抓 yfinance 全部歷史
.\.venv\Scripts\python backtest.py SPY QQQ 2330.TW --start 2010-01-01   # 多檔 + 總覽表
.\.venv\Scripts\python backtest.py SPY 2330.TW --strategy all   # 全部策略同區間比較
.\.venv\Scripts\python backtest.py AAPL --strategy breakout,volume_breakout
.\.venv\Scripts\python backtest.py 2330.TW 2454.TW --source finmind --strategy all  # 台股建議用 FinMind
.\.venv\Scripts\python backtest.py --csv my_prices.csv --trades # 用自己的資料,附交易明細
.\.venv\Scripts\python backtest.py SPY --out report.md          # 報告另存 Markdown
.\.venv\Scripts\python backtest.py --list                       # 列出可用策略
```

- CSV 需要 `Date`、`Close` 欄位;`Open`/`High`/`Low`/`Volume`/`Adj Close` 選填,欄名不分
  大小寫。有 `Adj Close` 時會自動還原權息;`volume_breakout` 需要 `Volume`。
- 資料有異常(例如台股單日漲跌超過漲跌停)時,報告會列出「⚠ 資料警告」,總覽表標 ⚠。
  Yahoo 的台股資料有已知錯誤(例如 0050 在 2014 年前沒有還原分割),台股建議加 `--source finmind`
  (自行還原權息,2003-07 起)。
- 籌碼策略的三大法人資料從 2012-05 開始;和其他策略一起跑時,全部策略都會從那之後比較。
  美股遇到籌碼策略會自動略過並在報告註記。
- 其他參數:`--end`(迄日)、`--cost`(每邊成本,預設 `0.001` = 0.1%)、`--source`
  (資料來源,預設 `.env` 的 `DATA_PROVIDER`)。完整說明:`python backtest.py -h`。

**跑後端測試:**

```powershell
cd backend
.\.venv\Scripts\pip install -r requirements-dev.txt
.\.venv\Scripts\pytest
```

## 文件

`docs/` 只保存在本機,已列入 `.gitignore`,所以 GitHub 上看不到。本機可參考:

- `docs/README.md`:文件索引(docs/ 各資料夾用途與放檔規則)
- `docs/architecture/system-overview.md`:系統總覽
- `docs/architecture/backend-architecture.md`:後端架構
- `docs/architecture/frontend-architecture.md`:前端架構

## 階段二(預告)

更穩的資料來源(Finnhub / 交易所 API)、通知推播。
(FinMind 台股資料、回測頁面、AI 交易計畫頁、選股掃描與排程頁已完成。)

> ⚠️ 本工具為個人研究輔助,**不構成投資建議**。
