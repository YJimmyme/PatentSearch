"""YAML 設定檔載入與預設值。"""

from __future__ import annotations

import copy
import os
from typing import Any, Dict, List

import yaml

DEFAULT_CONFIG: Dict[str, Any] = {
    "storage": {
        "db_path": "data/patents.db",
    },
    "report": {
        "output_dir": "reports",
        "max_table_rows": 300,     # 報告中「全部專利」表格列數上限
        "recent_years": 3,          # 新興技術分析的近年視窗
    },
    "tree": {                       # 技術樹（逐層限縮索引）
        "max_depth": 5,             # 最多展開層數
        "min_count": 2,             # 子節點最少件數（低於併入「其他」）
        "leaf_size": 8,             # 件數 ≤ 此值就不再往下分
        "top_children": 8,          # 每層最多子節點數
        "key_patents_per_node": 5,  # 每節點列出的代表專利數
    },
    "schedule": {
        "every": "daily",          # daily / weekly / hourly / 30m / 6h
        "at": "07:30",             # daily/weekly 的執行時刻
        "weekday": "mon",           # weekly 的星期
    },
    "sources": {
        "gpss": {
            "enabled": False,
            "endpoint": "https://tiponet.tipo.gov.tw/gpss1/gpsskmc/gpssapi",
            "user_code": "",
            "databases": "TWA,TWB",
            "query_field": "AX",    # AX=全文、TI=名稱、AB=摘要、CL=申請專利範圍
            "max_results": 500,
            "timeout": 60,
            "extra_params": {},
        },
        "patentsview": {
            "enabled": False,
            "endpoint": "https://search.patentsview.org/api/v1/patent/",
            "api_key": "",
            "max_results": 500,
            "timeout": 60,
        },
        "localjson": {
            "enabled": False,
            "path": "examples/sample_patents.json",
        },
    },
    "topics": [],
    "notify": {
        "email": {
            "enabled": False,
            "smtp_host": "",
            "smtp_port": 587,
            "starttls": True,
            "username": "",
            "password": "",
            "from_addr": "",
            "to_addrs": [],
        },
        "webhook": {
            "enabled": False,
            "url": "",
        },
    },
}


class ConfigError(Exception):
    pass


def _deep_merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (override or {}).items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def load_config(path: str = "config.yaml") -> Dict[str, Any]:
    """讀取 YAML 設定檔並套用預設值；環境變數可覆寫 API 金鑰。

    支援的環境變數：GPSS_USER_CODE、PATENTSVIEW_API_KEY。
    """
    if not os.path.exists(path):
        raise ConfigError(
            f"找不到設定檔 {path}。請先執行 `patentsearch init` 產生範本，"
            "或以 --config 指定路徑。"
        )
    with open(path, "r", encoding="utf-8") as f:
        user_cfg = yaml.safe_load(f) or {}
    cfg = _deep_merge(DEFAULT_CONFIG, user_cfg)

    env_gpss = os.environ.get("GPSS_USER_CODE")
    if env_gpss:
        cfg["sources"]["gpss"]["user_code"] = env_gpss
    env_pv = os.environ.get("PATENTSVIEW_API_KEY")
    if env_pv:
        cfg["sources"]["patentsview"]["api_key"] = env_pv

    _validate(cfg)
    return cfg


def _validate(cfg: dict) -> None:
    topics = cfg.get("topics") or []
    if not isinstance(topics, list):
        raise ConfigError("topics 必須是清單。")
    names = set()
    for t in topics:
        if not isinstance(t, dict) or not t.get("name"):
            raise ConfigError("每個 topic 都要有 name 欄位。")
        if t["name"] in names:
            raise ConfigError(f"topic 名稱重複：{t['name']}")
        names.add(t["name"])
        if not t.get("keywords"):
            raise ConfigError(f"topic「{t['name']}」缺少 keywords。")


def topic_sources(cfg: dict, topic: dict) -> List[str]:
    """取得某主題實際要查的來源清單（未指定就用所有已啟用來源）。"""
    wanted = topic.get("sources")
    enabled = [
        name for name, scfg in cfg["sources"].items() if scfg.get("enabled")
    ]
    if not wanted:
        return enabled
    return [s for s in wanted if s in cfg["sources"]]


CONFIG_TEMPLATE = """\
# patentsearch 設定檔
# 用法：複製為 config.yaml 後修改，或直接 `patentsearch init` 產生。

storage:
  db_path: data/patents.db          # SQLite 資料庫位置

report:
  output_dir: reports               # 報告輸出目錄
  max_table_rows: 300               # 報告內專利明細表最多列數
  recent_years: 3                   # 新興技術分析採用的「近 N 年」視窗

# 技術樹（決策樹式逐層限縮索引）
tree:
  max_depth: 5                      # 最多展開層數（IPC 大類→類→次類→主目→關鍵詞）
  min_count: 2                      # 子節點最少件數，低於此併入「其他」
  leaf_size: 8                      # 節點件數 ≤ 此值就不再往下分
  top_children: 8                   # 每層最多保留的子節點數
  key_patents_per_node: 5           # 每個節點列出的代表專利數

# 定期檢索排程（patentsearch watch 使用）
schedule:
  every: daily                      # daily / weekly / hourly / 30m / 6h
  at: "07:30"                       # daily / weekly 的執行時間
  weekday: mon                      # weekly 時的星期（mon..sun）

sources:
  # 中華民國專利資訊檢索系統 GPSS（經濟部智慧財產局）
  # 請先到 https://gpss.tipo.gov.tw 註冊會員並申請「開放API」取得 userCode。
  gpss:
    enabled: false
    user_code: "YOUR_GPSS_USER_CODE"    # 也可用環境變數 GPSS_USER_CODE
    databases: "TWA,TWB"            # TWA 公開、TWB 公告；亦可加 USA,USB,JPA,JPB,EPA,EPB,CNA,CNB,KRA,KRB...
    query_field: "AX"               # 檢索欄位：AX 全文 / TI 名稱 / AB 摘要 / CL 申請專利範圍
    max_results: 500                # 單次取回上限（GPSS API 每次最多 1000）
    # extra_params:                 # 若 TIPO 規格調整，可在此補參數
    #   patTY: "I"

  # USPTO PatentsView Search API（美國專利）
  # 請至 https://patentsview.org 申請免費 API key。
  patentsview:
    enabled: false
    api_key: "YOUR_PATENTSVIEW_API_KEY" # 也可用環境變數 PATENTSVIEW_API_KEY
    max_results: 500

  # 本地 JSON 檔（示範 / 匯入其他系統匯出的資料用）
  localjson:
    enabled: false
    path: examples/sample_patents.json

# 檢索主題：每個主題有自己的關鍵字組合，各自獨立分析
topics:
  - name: 太陽能電池
    keywords:
      - 太陽能電池
      - solar cell
      - photovoltaic
    # sources: [gpss]               # 不指定則使用所有 enabled 的來源

  # - name: 固態電池
  #   keywords: ["固態電池", "solid state battery"]

# 檢索完成通知（可選）
notify:
  email:
    enabled: false
    smtp_host: smtp.gmail.com
    smtp_port: 587
    starttls: true
    username: you@example.com
    password: "app-password"
    from_addr: you@example.com
    to_addrs: [you@example.com]
  webhook:                          # 例如 Slack/Teams incoming webhook
    enabled: false
    url: ""
"""


def write_template(path: str = "config.yaml", overwrite: bool = False) -> str:
    if os.path.exists(path) and not overwrite:
        raise ConfigError(f"{path} 已存在，若要覆寫請加 --force。")
    with open(path, "w", encoding="utf-8") as f:
        f.write(CONFIG_TEMPLATE)
    return path
