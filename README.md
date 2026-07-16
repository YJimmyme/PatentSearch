# PatentSearch — 定期專利檢索與分析平台

一個可排程的專利檢索與情報平台：定期到各專利檢索系統（TIPO **GPSS**、
USPTO **PatentsView**…）以你設定的關鍵字撈取相關專利，去重存入本地資料庫，
並提供 **IPTECH 式**分析——專利佈局矩陣、技術熱點、申請趨勢、競爭者排名、
新興技術偵測、技術樹逐層限縮索引。

提供兩種使用方式：**MVC 架構的 Web 平台**（`patentsearch serve` 一鍵啟動，
瀏覽器操作全部功能），以及 **CLI**（適合 cron 自動化與產出單檔報告）。

![Web 平台儀表板](docs/web_dashboard.png)
![Web 平台主題分析](docs/web_topic.png)

## 功能特色

- **Web 平台（MVC）**：儀表板、主題管理（新增／刪除／立即檢索）、
  互動式分析圖表、技術樹、專利清單篩選與分頁、CSV 下載、
  背景檢索與自動更新——`patentsearch serve` 一行啟動
- **多來源檢索**：內建三種來源，採轉接器（adapter）架構，容易再擴充
  - `gpss`：經濟部智慧財產局 GPSS 全球專利檢索系統（開放 API）
  - `patentsview`：USPTO PatentsView Search API（美國專利）
  - `localjson`：本地 JSON 檔（示範資料／匯入其他系統的匯出檔）
- **主題（topic）管理**：每組關鍵字一個主題，各自獨立累積資料與分析；
  可在 config.yaml 設定，也可直接在 Web 介面新增
- **定期檢索**：內建排程器（每日／每週／每 N 小時），可搭配 crontab，
  或 `serve --with-scheduler` 讓 Web 服務同時肩負排程
- **去重與新案偵測**：SQLite 儲存，每次執行自動比對出「本次新增」案件
- **IPTECH 式分析**（詳見下方〈分析功能〉）
- **技術樹（決策樹式逐層限縮）**：由粗到細一路點開節點，
  索引到最關鍵、最聚焦的少數專利（詳見下方〈技術樹〉）
- **單檔 HTML 報告**：內嵌 SVG 圖表，離線可開、可直接列印或轉寄
- **CSV 匯出**：Excel 直接開啟（UTF-8 BOM）
- **完成通知**：Email（SMTP）或 Webhook（Slack / Teams 相容）
- **零重量級相依**：只需要 `requests` 與 `PyYAML`；Web 平台使用
  標準函式庫 WSGI，不需安裝任何 Web 框架與資料庫伺服器

## 快速開始（Web 平台）

```bash
# 1. 安裝（Python 3.9+）
pip install -e .

# 2. 產生設定檔（先把 localjson 的 enabled 改 true 即可用示範資料體驗）
patentsearch init

# 3. 啟動 Web 平台
patentsearch serve                      # http://localhost:8000/
patentsearch serve --with-scheduler     # 同時啟動背景定期檢索
patentsearch serve --host 0.0.0.0 --port 8080   # 區網分享
```

打開瀏覽器即可：新增主題 → 按「立即檢索」→ 完成後自動更新頁面，
點主題卡的「分析」「技術樹」「專利清單」瀏覽各項功能。

> Web 平台未內建帳號驗證，屬個人／團隊內網工具；
> 若要對外開放請置於反向代理（nginx 等）之後並自行加上驗證。

## 快速開始（CLI）

CLI 適合 cron 自動化與產出可轉寄的單檔報告，與 Web 平台共用同一個資料庫。

```bash
patentsearch init          # 產生設定檔（若尚未產生）
patentsearch run           # 檢索 → 入庫 → 分析 → 報告
# 打開 reports/latest_太陽能電池.html 查看單檔分析報告
```

執行結果類似：

```
▶ 主題「太陽能電池」（關鍵字：太陽能, solar, photovoltaic, perovskite）
  [localjson] 取得 136 件，新增 136 件
  報告：reports/report_太陽能電池_20260716_044409.html
  CSV ：reports/patents_太陽能電池.csv
```

## 接上真實檢索系統

### GPSS（中華民國專利／全球專利）

1. 到 [GPSS](https://gpss.tipo.gov.tw) 註冊會員，於「加值服務」申請
   **開放 API（Open Data API）** 取得 `userCode`。
2. 在 `config.yaml` 填入：

```yaml
sources:
  gpss:
    enabled: true
    user_code: "你的userCode"   # 或改用環境變數 GPSS_USER_CODE
    databases: "TWA,TWB"        # TWA 公開、TWB 公告；可加 USA,USB,JPA,JPB,EPA,EPB,CNA,CNB,KRA,KRB
    query_field: "AX"           # AX 全文 / TI 名稱 / AB 摘要 / CL 申請專利範圍
    max_results: 500
```

> **注意**：GPSS API 的參數與回應格式以 TIPO 官方文件為準。本工具的
> 回應解析器對格式差異有容錯設計，且送出的參數可透過
> `query_field` / `export_fields` / `extra_params` 調整，若 TIPO 調整
> 規格，通常改設定即可、不需改程式。

### PatentsView（美國專利）

1. 到 [patentsview.org](https://patentsview.org) 免費申請 API key。
2. 設定：

```yaml
sources:
  patentsview:
    enabled: true
    api_key: "你的APIKey"       # 或環境變數 PATENTSVIEW_API_KEY
```

### 匯入其他系統的資料（localjson）

從其他檢索系統（Espacenet、Google Patents、Derwent…）匯出的清單，
整理成以下 JSON 格式即可納入同一套分析流程：

```json
[
  {
    "doc_id": "TW202412345",
    "title": "太陽能電池模組",
    "abstract": "……",
    "applicants": ["甲公司"],
    "inventors": ["林OO"],
    "ipc": ["H01L 31/042"],
    "app_date": "2023-01-05",
    "pub_date": "2024-03-01",
    "country": "TW",
    "url": "https://…"
  }
]
```

## 定期執行

### 方式一：內建排程器（常駐）

```yaml
schedule:
  every: daily      # daily / weekly / hourly / 30m / 6h
  at: "07:30"
  weekday: mon      # weekly 時使用
```

```bash
patentsearch watch    # 常駐執行，Ctrl+C 停止；每次執行都會重讀 config
```

### 方式二：系統排程（建議伺服器使用）

```bash
# crontab -e：每天早上 7:30 執行
30 7 * * * cd /path/to/PatentSearch && /usr/bin/python3 -m patentsearch run >> cron.log 2>&1
```

Windows 可用「工作排程器」建立同樣的 `python -m patentsearch run` 工作。

## 指令一覽

| 指令 | 說明 |
|---|---|
| `patentsearch serve` | 啟動 Web 平台（`--host` `--port` `--with-scheduler`） |
| `patentsearch init` | 產生 `config.yaml` 設定範本 |
| `patentsearch run` | 執行所有主題：檢索 → 入庫去重 → 分析 → 報告 |
| `patentsearch run -t 太陽能電池` | 只執行單一主題 |
| `patentsearch watch` | 常駐模式，依 `schedule` 設定定期執行 |
| `patentsearch analyze` | 不重新檢索，用資料庫既有資料重建報告 |
| `patentsearch tree -t 太陽能電池` | 重建該主題的技術樹 HTML（`--print` 改印 ASCII 樹） |
| `patentsearch search -q "固態電池,solid state battery" -s gpss` | 臨時檢索（可加 `--save-topic` 存入主題） |
| `patentsearch list` | 各主題累計統計與最近執行紀錄 |
| `patentsearch export -t 太陽能電池` | 匯出該主題全部專利 CSV |

## 分析功能（IPTECH 式）

每次 `run` / `analyze` 產出的報告包含：

| 區塊 | 用途 |
|---|---|
| 年度申請／公開趨勢 | 研發投入節奏；申請年與公開年雙曲線 |
| 主要申請人排名 | 找出領域內的主要競爭者 |
| IPC 技術分類分布 | 技術集中在哪些分類（subclass + section 兩層） |
| **專利佈局矩陣**（申請人 × IPC） | 各競爭者在各技術的著墨深淺；空白處即可能的佈局缺口或迴避設計空間 |
| **技術熱點**（年度 × IPC） | 熱區隨時間移動的熱力圖 |
| **新興技術** | 近 N 年 vs 前 N 年成長率排名，偵測升溫中的子技術 |
| 熱門關鍵詞 | 標題／摘要高頻技術用語（中英文皆可，不需斷詞套件） |
| 各國佈局 | 依公開／公告國別統計 |
| 主要發明人 | 核心研發人員 |
| 本次新增專利 | 與上次執行比對出的新案清單（定期監控的重點） |
| 專利明細 | 全部案件表格（含連結），另有完整 CSV |

## 技術樹：決策樹式逐層限縮索引

![技術樹範例](docs/tree_sample.png)

每次 `run` / `analyze` 會一併產出 `reports/tree_主題.html`（主報告
右上角也有連結）。它把主題的全部專利做成一棵可逐層點開的樹：

```
全部專利 → IPC 大類 → IPC 類 → IPC 次類 → IPC 主目 → 關鍵詞
```

- **每往下一層，條件就更限縮**：以各案第一個 IPC（主分類）歸類，
  子節點互斥；件數太少的子節點自動併入「其他」，
  只有一個子節點的層級會自動跳過。
- **關鍵詞層用「鑑別詞」分群**：自動剔除整個主題到處都出現的
  樣板詞，只留下該節點特有的技術用語（中英文皆可，無需斷詞套件）。
- **每個節點列出「代表專利」**，評分公式透明：
  關鍵詞命中（標題 ×3／摘要 ×1）＋已公告 +2 ＋新近度 0~3 ＋ IPC 廣度 ≤3。
  一路展開到葉節點，就是這條技術路徑上最關鍵的少數案件。
- 樹的深度、節點數、代表專利數都可在 `config.yaml` 的 `tree:` 區塊調整；
  `patentsearch tree -t 主題 --print` 可直接在終端機看 ASCII 樹。

## 設定檔說明

完整範例見 [`config.example.yaml`](config.example.yaml)。重點欄位：

```yaml
topics:                       # 想長期監控的技術主題，可設多個
  - name: 固態電池
    keywords: ["固態電池", "solid state battery", "solid electrolyte"]
    sources: [gpss, patentsview]   # 省略則用所有 enabled 的來源

report:
  recent_years: 3             # 新興技術分析的視窗長度

notify:
  email:   { enabled: true, ... }   # SMTP 通知
  webhook: { enabled: true, url: "https://hooks.slack.com/..." }
```

## 擴充新的檢索來源

1. 在 `patentsearch/sources/` 新增檔案，繼承 `PatentSource`、
   實作 `search(keywords) -> list[Patent]`（把來源欄位對應成標準
   `Patent` 欄位即可，`models.py` 有日期／IPC／多值欄位的正規化工具）。
2. 在 `patentsearch/sources/__init__.py` 的 `SOURCE_REGISTRY` 登記。
3. 在 `config.py` 的 `DEFAULT_CONFIG["sources"]` 加上預設設定。

之後所有主題、排程、分析、報告功能自動適用新來源。

## 專案結構（MVC）

```
patentsearch/
├── cli.py                  # 命令列介面（serve/run/watch/analyze/tree/…）
├── service.py              # 服務層：檢索→入庫→分析→報告的核心流程（CLI 與 Web 共用）
├── config.py               # YAML 設定載入／範本
│
│  ── Model ──
├── models.py               # Patent 標準資料模型與欄位正規化
├── storage.py              # SQLite 儲存、去重、主題、查詢篩選、檢索歷史
├── sources/                # 檢索來源轉接器（GPSS、PatentsView、localjson）
├── analysis/               # 趨勢、佈局矩陣、熱點、新興技術、關鍵詞、技術樹
│
│  ── View / 報告 ──
├── report/                 # SVG 圖表、單檔 HTML 報告、技術樹頁面、CSV
│
│  ── Web 平台（MVC） ──
├── web/
│   ├── app.py              # WSGI 應用組裝與開發伺服器（標準函式庫）
│   ├── router.py           # 路由器（/topics/{name}/… → controller）
│   ├── http.py             # Request / Response 抽象
│   ├── jobs.py             # 背景檢索工作管理（Web 觸發的「立即檢索」）
│   ├── controllers/        # Controller：解析請求 → 呼叫 Service → 選 View
│   └── views/              # View：純函式（資料 → HTML），含設計系統 CSS
│
├── scheduler.py            # 輕量排程器（watch / serve --with-scheduler）
└── notify.py               # Email / Webhook 通知
```

`WebApp` 是標準 WSGI 應用，開發時用內建伺服器即可；
正式部署可直接掛上 gunicorn / uWSGI（`patentsearch.web.app:WebApp`）。

## 測試

```bash
python3 -m unittest discover -s tests -v    # 72 個測試，涵蓋 CLI 與 Web 端到端流程
```

## 限制與免責

- 各 API 的用量限制、資料涵蓋範圍與授權條款以各官方網站為準；請設定
  合理的檢索頻率（工具已內建最短 5 分鐘的間隔保護）。
- `examples/sample_patents.json` 為**虛構示範資料**，公司與案件皆非真實。
- 分析結果僅供技術情報參考，實際專利權利範圍請以各專利局公告與
  專業人員意見為準。
