"""服務層（Service Layer）：檢索 → 入庫 → 分析 → 報告的核心流程。

CLI 與 Web 平台（MVC 的 Controller）都呼叫這一層，
確保兩種介面的行為一致。此層只依賴 Model（storage / sources /
analysis / report），不碰 HTTP 與命令列細節。
"""

from __future__ import annotations

import os
import re
from typing import Callable, Dict, List, Optional

from patentsearch.analysis import analyze_topic
from patentsearch.analysis.tree import build_tree
from patentsearch.config import ConfigError, topic_sources
from patentsearch.models import Patent
from patentsearch.report import export_csv, write_report, write_tree_report
from patentsearch.sources import SourceError, create_source
from patentsearch.storage import Store


def safe_name(name: str) -> str:
    return re.sub(r"[^\w一-鿿-]+", "_", name).strip("_") or "topic"


def merged_topics(cfg: dict, store: Store) -> List[dict]:
    """設定檔主題 ∪ Web 建立的主題（同名時設定檔優先）。

    回傳的每個 topic dict 都帶 origin 欄位：'config' 或 'web'。
    """
    topics: Dict[str, dict] = {}
    for t in store.list_topics():
        topics[t["name"]] = {**t, "origin": "web"}
    for t in cfg.get("topics") or []:
        topics[t["name"]] = {**t, "origin": "config"}
    return list(topics.values())


def find_topic(cfg: dict, store: Store, name: str) -> Optional[dict]:
    for t in merged_topics(cfg, store):
        if t["name"] == name:
            return t
    return None


def build_topic_tree(cfg: dict, patents: List[Patent],
                     keywords: List[str]):
    """依設定檔的 tree 參數建立技術樹，回傳根節點。"""
    tcfg = cfg.get("tree") or {}
    return build_tree(
        patents, search_keywords=keywords,
        max_depth=int(tcfg.get("max_depth", 5)),
        min_count=int(tcfg.get("min_count", 2)),
        leaf_size=int(tcfg.get("leaf_size", 8)),
        top_children=int(tcfg.get("top_children", 8)),
        key_patents_per_node=int(tcfg.get("key_patents_per_node", 5)),
    )


def write_tree(cfg: dict, topic_name: str, patents: List[Patent],
               keywords: List[str]) -> str:
    """建立技術樹並輸出 HTML，回傳檔案路徑。"""
    root = build_topic_tree(cfg, patents, keywords)
    return write_tree_report(
        topic_name, root, cfg["report"]["output_dir"],
        back_href=f"latest_{safe_name(topic_name)}.html",
    )


def run_topic(cfg: dict, store: Store, topic: dict,
              make_report: bool = True,
              log: Callable[[str], None] = print) -> dict:
    """檢索單一主題：抓取 → 去重入庫 → 分析 → 產出報告。"""
    name = topic["name"]
    keywords: List[str] = list(topic.get("keywords") or [])
    sources = topic_sources(cfg, topic)
    errors: List[str] = []
    new_items: List[Patent] = []

    if not sources:
        errors.append("沒有可用來源：請在 config.yaml 將至少一個 source 設為 enabled，"
                      "或在 topic 的 sources 指定。")

    for src_name in sources:
        try:
            src = create_source(src_name, cfg["sources"].get(src_name) or {})
            fetched = src.search(keywords)
            fresh = store.upsert_patents(name, fetched)
            new_items.extend(fresh)
            store.record_run(name, src_name, src.describe_query(keywords),
                             len(fetched), len(fresh), ok=True)
            log(f"  [{src_name}] 取得 {len(fetched)} 件，新增 {len(fresh)} 件")
        except SourceError as e:
            errors.append(f"[{src_name}] {e}")
            store.record_run(name, src_name, " OR ".join(keywords),
                             0, 0, ok=False, message=str(e))
            log(f"  [{src_name}] 失敗：{e}")

    all_patents = store.patents_for_topic(name)
    analysis = analyze_topic(
        name, all_patents, new_patents=new_items, search_keywords=keywords,
        recent_years=int(cfg["report"].get("recent_years", 3)),
    )

    report_path = ""
    if make_report and all_patents:
        out_dir = cfg["report"]["output_dir"]
        tree_path = write_tree(cfg, name, all_patents, keywords)
        report_path = write_report(
            analysis, out_dir, sources=sources,
            max_table_rows=int(cfg["report"].get("max_table_rows", 300)),
            tree_href=os.path.basename(tree_path),
        )
        csv_path = os.path.join(out_dir, f"patents_{safe_name(name)}.csv")
        export_csv(all_patents, csv_path)
        log(f"  報告　：{report_path}")
        log(f"  技術樹：{tree_path}")
        log(f"  CSV 　：{csv_path}")

    return {
        "topic": name,
        "total": len(all_patents),
        "new_count": len(new_items),
        "report_path": report_path,
        "errors": errors,
    }


def run_all(cfg: dict, only_topic: Optional[str] = None,
            make_report: bool = True,
            log: Callable[[str], None] = print) -> List[dict]:
    """執行所有主題（設定檔 + Web 建立的主題）。"""
    results = []
    with Store(cfg["storage"]["db_path"]) as store:
        topics = merged_topics(cfg, store)
        if only_topic:
            topics = [t for t in topics if t["name"] == only_topic]
            if not topics:
                raise ConfigError(f"找不到主題：{only_topic}")
        if not topics:
            raise ConfigError("尚未設定任何 topics（config.yaml 或 Web 平台皆可新增）。")
        for t in topics:
            log(f"▶ 主題「{t['name']}」（關鍵字：{', '.join(t['keywords'])}）")
            results.append(run_topic(cfg, store, t,
                                     make_report=make_report, log=log))
    return results
