"""patentsearch 命令列介面。

指令總覽：
    patentsearch init                 產生 config.yaml 設定範本
    patentsearch run                  執行所有主題檢索＋分析＋報告
    patentsearch run --topic 太陽能電池   只跑單一主題
    patentsearch watch                常駐模式，依 schedule 設定定期執行
    patentsearch analyze              不重新檢索，直接用資料庫重建分析報告
    patentsearch search -q "solar"    臨時檢索（不需要先設定主題）
    patentsearch list                 顯示各主題累計統計與最近執行紀錄
    patentsearch export --topic 太陽能電池  匯出主題專利清單 CSV
"""

from __future__ import annotations

import argparse
import os
import sys
from typing import List, Optional

from patentsearch import __version__
from patentsearch.analysis import analyze_topic
from patentsearch.analysis.tree import build_tree, format_tree_text
from patentsearch.config import (ConfigError, load_config, topic_sources,
                                 write_template)
from patentsearch.notify import notify_all
from patentsearch.report import export_csv, write_report
from patentsearch.scheduler import run_forever
from patentsearch.service import (find_topic, run_all, safe_name as _safe,
                                  write_tree as _write_tree)
from patentsearch.sources import SOURCE_REGISTRY, SourceError, create_source
from patentsearch.storage import Store


def log(msg: str) -> None:
    print(msg, flush=True)


# ---------------------------------------------------------------- 子指令

def cmd_init(args) -> int:
    try:
        path = write_template(args.config, overwrite=args.force)
    except ConfigError as e:
        log(str(e))
        return 1
    log(f"已產生設定範本：{path}")
    log("下一步：填入 GPSS userCode 或 PatentsView API key、設定 topics，"
        "然後執行 `patentsearch run`。")
    return 0


def cmd_run(args) -> int:
    cfg = load_config(args.config)
    results = run_all(cfg, only_topic=args.topic,
                      make_report=not args.no_report, log=log)
    notify_all(cfg.get("notify"), results, log=log)
    _print_summary(results)
    return 0 if all(not r["errors"] for r in results) else 2


def cmd_watch(args) -> int:
    cfg = load_config(args.config)

    def job() -> None:
        # 每次執行都重讀設定，改 config 不用重啟 watch
        current = load_config(args.config)
        results = run_all(current, log=log)
        notify_all(current.get("notify"), results, log=log)
        _print_summary(results)

    try:
        run_forever(cfg.get("schedule") or {}, job, log=log)
    except KeyboardInterrupt:
        log("\n已停止排程。")
    return 0


def cmd_serve(args) -> int:
    """啟動 Web 平台（MVC）。"""
    from patentsearch.web.app import serve  # 延遲載入，避免循環相依
    cfg = load_config(args.config)
    try:
        serve(args.config, cfg, host=args.host, port=args.port,
              with_scheduler=args.with_scheduler, log=log)
    except KeyboardInterrupt:
        log("\n已停止 Web 服務。")
    return 0


def cmd_analyze(args) -> int:
    cfg = load_config(args.config)
    from patentsearch.service import merged_topics
    with Store(cfg["storage"]["db_path"]) as store:
        topics = merged_topics(cfg, store)
        if args.topic:
            topics = [t for t in topics if t["name"] == args.topic]
            if not topics:
                raise ConfigError(f"找不到主題：{args.topic}")
        for t in topics:
            patents = store.patents_for_topic(t["name"])
            if not patents:
                log(f"主題「{t['name']}」資料庫中沒有資料，請先執行 run。")
                continue
            analysis = analyze_topic(
                t["name"], patents, search_keywords=t.get("keywords") or [],
                recent_years=int(cfg["report"].get("recent_years", 3)),
            )
            tree_path = _write_tree(cfg, t["name"], patents,
                                    list(t.get("keywords") or []))
            path = write_report(
                analysis, cfg["report"]["output_dir"],
                sources=topic_sources(cfg, t),
                max_table_rows=int(cfg["report"].get("max_table_rows", 300)),
                tree_href=os.path.basename(tree_path),
            )
            log(f"已重建報告：{path}")
            log(f"已重建技術樹：{tree_path}")
    return 0


def cmd_tree(args) -> int:
    """建立／顯示技術樹（決策樹式逐層限縮索引）。"""
    cfg = load_config(args.config)
    with Store(cfg["storage"]["db_path"]) as store:
        topic_cfg = find_topic(cfg, store, args.topic)
        patents = store.patents_for_topic(args.topic)
    keywords = list(topic_cfg.get("keywords") or []) if topic_cfg else []
    if not patents:
        log(f"主題「{args.topic}」資料庫中沒有資料，請先執行 run。")
        return 1

    tcfg = dict(cfg.get("tree") or {})
    if args.depth is not None:
        tcfg["max_depth"] = args.depth
    if args.leaf_size is not None:
        tcfg["leaf_size"] = args.leaf_size
    cfg["tree"] = tcfg

    if args.print_tree:
        root = build_tree(
            patents, search_keywords=keywords,
            max_depth=int(tcfg.get("max_depth", 5)),
            min_count=int(tcfg.get("min_count", 2)),
            leaf_size=int(tcfg.get("leaf_size", 8)),
            top_children=int(tcfg.get("top_children", 8)),
        )
        log(format_tree_text(root))
        return 0

    path = _write_tree(cfg, args.topic, patents, keywords)
    log(f"技術樹已輸出：{path}")
    return 0


def cmd_search(args) -> int:
    cfg = load_config(args.config)
    keywords = [k.strip() for k in args.query.split(",") if k.strip()]
    if not keywords:
        log("請以 -q 提供關鍵字（逗號分隔多組）。")
        return 1
    src_cfg = cfg["sources"].get(args.source)
    if src_cfg is None:
        log(f"未知來源：{args.source}（可用：{', '.join(SOURCE_REGISTRY)}）")
        return 1
    src = create_source(args.source, src_cfg)
    try:
        patents = src.search(keywords)
    except SourceError as e:
        log(f"檢索失敗：{e}")
        return 2
    log(f"共取得 {len(patents)} 件：\n")
    for p in patents[: args.limit]:
        date = p.app_date or p.pub_date or "—"
        applicants = "; ".join(p.applicants[:2]) or "—"
        log(f"  {p.doc_id:<18} {date:<12} {applicants:<30} {p.title[:40]}")
    if len(patents) > args.limit:
        log(f"  …（其餘 {len(patents) - args.limit} 件省略，可用 --limit 調整）")
    if args.save_topic:
        with Store(cfg["storage"]["db_path"]) as store:
            fresh = store.upsert_patents(args.save_topic, patents)
            store.record_run(args.save_topic, args.source,
                             " OR ".join(keywords), len(patents), len(fresh))
        log(f"\n已存入主題「{args.save_topic}」（新增 {len(fresh)} 件）。")
    return 0


def cmd_list(args) -> int:
    cfg = load_config(args.config)
    with Store(cfg["storage"]["db_path"]) as store:
        stats = store.topic_stats()
        if not stats:
            log("資料庫尚無資料，請先執行 `patentsearch run`。")
            return 0
        log("主題統計：")
        for s in stats:
            log(f"  ◆ {s['topic']}：{s['total']} 件"
                f"（{s['earliest'] or '—'} ~ {s['latest'] or '—'}，"
                f"最後更新 {s['last_seen'][:16] if s['last_seen'] else '—'}）")
        log("\n最近執行紀錄：")
        for r in store.recent_runs(10):
            status = "OK" if r["ok"] else f"失敗：{r['message'][:60]}"
            log(f"  {r['ran_at'][:16]}  {r['topic']} / {r['source']}  "
                f"取得 {r['fetched']} 新增 {r['new_count']}  {status}")
    return 0


def cmd_export(args) -> int:
    cfg = load_config(args.config)
    with Store(cfg["storage"]["db_path"]) as store:
        patents = store.patents_for_topic(args.topic)
    if not patents:
        log(f"主題「{args.topic}」沒有資料。")
        return 1
    out = args.out or os.path.join(
        cfg["report"]["output_dir"], f"patents_{_safe(args.topic)}.csv")
    export_csv(patents, out)
    log(f"已匯出 {len(patents)} 件 → {out}")
    return 0


def _print_summary(results: List[dict]) -> None:
    log("\n==== 執行摘要 ====")
    for r in results:
        log(f"  {r['topic']}：累計 {r['total']} 件，本次新增 {r['new_count']} 件")
        for err in r["errors"]:
            log(f"    ⚠ {err}")


# ---------------------------------------------------------------- 進入點

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="patentsearch",
        description="定期專利檢索與分析輔助工具（GPSS / PatentsView / 本地資料）",
    )
    parser.add_argument("--version", action="version",
                        version=f"patentsearch {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    def add_config(p):
        p.add_argument("--config", "-c", default="config.yaml",
                       help="設定檔路徑（預設 config.yaml）")

    p = sub.add_parser("init", help="產生設定檔範本")
    p.add_argument("--config", "-c", default="config.yaml")
    p.add_argument("--force", action="store_true", help="覆寫既有檔案")
    p.set_defaults(func=cmd_init)

    p = sub.add_parser("run", help="執行檢索＋分析＋報告（可搭配 cron）")
    add_config(p)
    p.add_argument("--topic", "-t", help="只執行指定主題")
    p.add_argument("--no-report", action="store_true", help="只更新資料庫，不產報告")
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("watch", help="常駐定期執行（依 schedule 設定）")
    add_config(p)
    p.set_defaults(func=cmd_watch)

    p = sub.add_parser("serve", help="啟動 Web 平台（瀏覽器操作全部功能）")
    add_config(p)
    p.add_argument("--host", default="127.0.0.1",
                   help="綁定位址（預設 127.0.0.1；區網分享用 0.0.0.0）")
    p.add_argument("--port", type=int, default=8000, help="埠號（預設 8000）")
    p.add_argument("--with-scheduler", action="store_true",
                   help="同時在背景啟動定期檢索排程（等同 watch）")
    p.set_defaults(func=cmd_serve)

    p = sub.add_parser("analyze", help="以資料庫既有資料重建分析報告")
    add_config(p)
    p.add_argument("--topic", "-t", help="只重建指定主題")
    p.set_defaults(func=cmd_analyze)

    p = sub.add_parser("tree", help="技術樹：決策樹式逐層限縮索引")
    add_config(p)
    p.add_argument("--topic", "-t", required=True)
    p.add_argument("--depth", type=int, help="最多展開層數（預設取設定檔）")
    p.add_argument("--leaf-size", type=int,
                   help="節點件數 ≤ 此值就不再往下分")
    p.add_argument("--print", dest="print_tree", action="store_true",
                   help="改在終端機印出 ASCII 樹（不輸出 HTML）")
    p.set_defaults(func=cmd_tree)

    p = sub.add_parser("search", help="臨時檢索（不需設定主題）")
    add_config(p)
    p.add_argument("--query", "-q", required=True,
                   help="關鍵字，逗號分隔多組（OR）")
    p.add_argument("--source", "-s", default="gpss",
                   help=f"來源（{'/'.join(SOURCE_REGISTRY)}，預設 gpss）")
    p.add_argument("--limit", type=int, default=20, help="顯示筆數上限")
    p.add_argument("--save-topic", help="順便把結果存入指定主題")
    p.set_defaults(func=cmd_search)

    p = sub.add_parser("list", help="顯示主題統計與最近執行紀錄")
    add_config(p)
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("export", help="匯出主題專利清單 CSV")
    add_config(p)
    p.add_argument("--topic", "-t", required=True)
    p.add_argument("--out", "-o", help="輸出路徑（預設 reports/patents_主題.csv）")
    p.set_defaults(func=cmd_export)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return args.func(args)
    except ConfigError as e:
        log(f"設定錯誤：{e}")
        return 1


if __name__ == "__main__":
    sys.exit(main())
