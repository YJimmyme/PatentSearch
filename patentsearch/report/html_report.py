"""單檔 HTML 分析報告與 CSV 匯出。"""

from __future__ import annotations

import csv
import html
import os
import re
from datetime import datetime
from typing import List, Optional, Sequence

from patentsearch.analysis.analyzer import TopicAnalysis
from patentsearch.models import IPC_SECTION_NAMES, Patent
from patentsearch.report import charts

_CSS = """
:root { --ink:#1f2937; --muted:#6b7280; --line:#e5e7eb; --bg:#f3f4f6;
        --card:#ffffff; --accent:#2563eb; }
* { box-sizing: border-box; }
body { margin:0; background:var(--bg); color:var(--ink);
  font-family:'Noto Sans TC','Microsoft JhengHei','PingFang TC','Segoe UI',sans-serif; }
.wrap { max-width: 900px; margin: 0 auto; padding: 24px 16px 64px; }
header.report h1 { font-size: 26px; margin: 0 0 4px; }
header.report .meta { color: var(--muted); font-size: 14px; }
.cards { display:flex; flex-wrap:wrap; gap:12px; margin:20px 0; }
.card { flex:1 1 150px; background:var(--card); border:1px solid var(--line);
  border-radius:10px; padding:14px 16px; }
.card .num { font-size:26px; font-weight:700; color:var(--accent); }
.card .lbl { font-size:13px; color:var(--muted); margin-top:2px; }
section { background:var(--card); border:1px solid var(--line);
  border-radius:10px; padding:18px 20px; margin:16px 0; overflow-x:auto; }
section h2 { font-size:18px; margin:0 0 4px; }
section p.desc { color:var(--muted); font-size:13px; margin:0 0 12px; }
table { border-collapse:collapse; width:100%; font-size:13px; }
th, td { border-bottom:1px solid var(--line); padding:6px 8px; text-align:left;
  vertical-align:top; }
th { background:#f9fafb; white-space:nowrap; }
tr:hover td { background:#f8fafc; }
a { color: var(--accent); text-decoration: none; }
a:hover { text-decoration: underline; }
.badge-new { background:#dcfce7; color:#166534; border-radius:6px;
  padding:1px 6px; font-size:12px; }
.growth-up { color:#dc2626; font-weight:600; }
.growth-flat { color:var(--muted); }
footer { color:var(--muted); font-size:12px; text-align:center; margin-top:32px; }
@media print { section { break-inside: avoid; } }
"""


def _e(s) -> str:
    return html.escape(str(s if s is not None else ""))


def render_report(a: TopicAnalysis, sources: Sequence[str] = (),
                  generated_at: Optional[datetime] = None,
                  max_table_rows: int = 300,
                  tree_href: Optional[str] = None) -> str:
    """把分析結果組成單檔 HTML 報告字串。"""
    now = generated_at or datetime.now()
    lo, hi = a.year_range
    year_span = f"{lo}–{hi}" if lo and hi else "—"
    applicant_count = len({n for p in a.patents for n in p.applicants})
    country_count = len([c for c, _ in a.countries if c != "未知"])

    # 圖表
    years = sorted(set(a.trend_app) | set(a.trend_pub))
    trend_svg = charts.line_chart(
        years,
        {
            "申請年": [a.trend_app.get(y, 0) for y in years],
            "公開/公告年": [a.trend_pub.get(y, 0) for y in years],
        },
    ) if years else charts._empty()
    applicants_svg = charts.hbar_chart(a.applicants)
    ipc_svg = charts.hbar_chart(a.ipc_dist)
    section_items = [(IPC_SECTION_NAMES.get(c, c), v) for c, v in a.ipc_section_dist]
    ipc_section_svg = charts.hbar_chart(section_items, color="#059669")
    apps, ipcs, matrix = a.layout_matrix
    layout_svg = charts.heatmap(apps, ipcs, matrix)
    hs_years, hs_ipcs, hs_matrix = a.hotspot
    hotspot_svg = charts.heatmap(hs_years, hs_ipcs, hs_matrix)
    keywords_svg = charts.hbar_chart(a.keywords[:20], color="#7c3aed")
    countries_svg = charts.hbar_chart(a.countries, color="#d97706")
    inventors_svg = charts.hbar_chart(a.inventors)

    emerging_rows = "".join(
        f"<tr><td>{_e(code)}</td><td>{recent}</td><td>{prev}</td>"
        f"<td class=\"{'growth-up' if g > 0 else 'growth-flat'}\">"
        f"{'▲' if g > 0 else '—'} {g * 100:+.0f}%</td></tr>"
        for code, recent, prev, g in a.emerging[:15]
    ) or '<tr><td colspan="4">資料不足（需要至少兩個時間視窗的資料）</td></tr>'

    new_table = _patent_table(a.new_patents, limit=max_table_rows) \
        if a.new_patents else "<p class='desc'>本次執行沒有新增專利。</p>"
    all_table = _patent_table(a.patents, limit=max_table_rows)
    truncated_note = (
        f"<p class='desc'>僅顯示前 {max_table_rows} 筆，完整清單請見 CSV 匯出。</p>"
        if len(a.patents) > max_table_rows else ""
    )

    src_text = "、".join(sources) if sources else "—"
    parts = [
        "<!DOCTYPE html><html lang='zh-Hant'><head><meta charset='utf-8'>",
        "<meta name='viewport' content='width=device-width, initial-scale=1'>",
        f"<title>專利分析報告：{_e(a.topic)}</title>",
        f"<style>{_CSS}</style></head><body><div class='wrap'>",
        "<header class='report'>",
        f"<h1>專利分析報告：{_e(a.topic)}</h1>",
        f"<div class='meta'>產生時間 {now:%Y-%m-%d %H:%M}｜資料來源 {_e(src_text)}"
        f"｜年度範圍 {year_span}"
        + (f"｜<a href='{_e(tree_href)}'>🌳 技術樹（逐層限縮索引）</a>"
           if tree_href else "")
        + "</div></header>",

        "<div class='cards'>",
        f"<div class='card'><div class='num'>{a.total}</div>"
        "<div class='lbl'>累計專利件數</div></div>",
        f"<div class='card'><div class='num'>{len(a.new_patents)}</div>"
        "<div class='lbl'>本次新增</div></div>",
        f"<div class='card'><div class='num'>{applicant_count}</div>"
        "<div class='lbl'>申請人數</div></div>",
        f"<div class='card'><div class='num'>{country_count}</div>"
        "<div class='lbl'>涵蓋國別</div></div>",
        "</div>",

        _section("年度申請／公開趨勢",
                 "以申請年觀察研發投入節奏；公開/公告年反映近 18 個月的未公開黑箱期。",
                 trend_svg),
        _section("主要申請人（競爭者佈局）",
                 "件數排名前列的申請人即為此技術領域的主要競爭者。",
                 applicants_svg),
        _section("IPC 技術分類分布",
                 "此主題的專利集中在哪些技術分類（IPC subclass）。",
                 ipc_svg + "<h3 style='font-size:14px;margin:16px 0 8px'>IPC Section 大類分布</h3>" + ipc_section_svg),
        _section("專利佈局矩陣（申請人 × IPC）",
                 "各主要申請人在各技術分類的著墨深淺——空白處可能是佈局缺口或迴避空間。",
                 layout_svg),
        _section("技術熱點（年度 × IPC）",
                 "顏色越深代表該年度該分類的案件越多，可觀察熱區隨時間的移動。",
                 hotspot_svg),
        _section("新興技術（成長率排名）",
                 "近年視窗相對前一視窗的件數成長率，用於偵測正在升溫的子技術。",
                 "<table><thead><tr><th>IPC</th><th>近期件數</th><th>前期件數</th>"
                 f"<th>成長率</th></tr></thead><tbody>{emerging_rows}</tbody></table>"),
        _section("熱門關鍵詞（標題／摘要）",
                 "由標題與摘要統計出的高頻技術用語（已排除檢索關鍵字本身）。",
                 keywords_svg),
        _section("各國佈局", "依公開/公告國別統計。", countries_svg),
        _section("主要發明人", "", inventors_svg),
        _section(f"本次新增專利（{len(a.new_patents)} 件）",
                 "與資料庫既有紀錄比對後，本次檢索才首次出現的案件。", new_table),
        _section(f"專利明細（共 {a.total} 件）", "", truncated_note + all_table),

        "<footer>由 patentsearch 自動產生｜資料僅供研究參考，"
        "實際權利範圍請以各專利局公告為準</footer>",
        "</div></body></html>",
    ]
    return "".join(parts)


def _section(title: str, desc: str, body: str) -> str:
    d = f"<p class='desc'>{_e(desc)}</p>" if desc else ""
    return f"<section><h2>{_e(title)}</h2>{d}{body}</section>"


def _patent_table(patents: Sequence[Patent], limit: int = 300) -> str:
    rows = []
    for p in list(patents)[:limit]:
        title = _e(p.title) or "（無標題）"
        link = f"<a href='{_e(p.url)}' target='_blank'>{_e(p.doc_id)}</a>" \
            if p.url else _e(p.doc_id)
        rows.append(
            f"<tr><td>{link}</td><td>{title}</td>"
            f"<td>{_e('; '.join(p.applicants[:3]))}</td>"
            f"<td>{_e('; '.join(p.ipc[:4]))}</td>"
            f"<td>{_e(p.app_date or p.pub_date)}</td>"
            f"<td>{_e(p.country)}</td></tr>"
        )
    if not rows:
        return "<p class='desc'>（無資料）</p>"
    return ("<table><thead><tr><th>號碼</th><th>名稱</th><th>申請人</th>"
            "<th>IPC</th><th>日期</th><th>國別</th></tr></thead>"
            f"<tbody>{''.join(rows)}</tbody></table>")


def _safe_name(name: str) -> str:
    return re.sub(r"[^\w一-鿿-]+", "_", name).strip("_") or "topic"


def write_report(a: TopicAnalysis, output_dir: str, sources: Sequence[str] = (),
                 max_table_rows: int = 300,
                 tree_href: Optional[str] = None) -> str:
    """輸出 HTML 報告，回傳檔案路徑。"""
    os.makedirs(output_dir, exist_ok=True)
    now = datetime.now()
    fname = f"report_{_safe_name(a.topic)}_{now:%Y%m%d_%H%M%S}.html"
    path = os.path.join(output_dir, fname)
    content = render_report(a, sources=sources, generated_at=now,
                            max_table_rows=max_table_rows,
                            tree_href=tree_href)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    # 同步更新 latest 捷徑，方便瀏覽器加書籤
    latest = os.path.join(output_dir, f"latest_{_safe_name(a.topic)}.html")
    with open(latest, "w", encoding="utf-8") as f:
        f.write(content)
    return path


def patents_csv_text(patents: Sequence[Patent]) -> str:
    """把專利清單轉成 CSV 內容字串（Web 下載與檔案匯出共用）。"""
    import io
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["號碼", "名稱", "摘要", "申請人", "發明人", "IPC",
                "申請日", "公開/公告日", "國別", "種類", "來源", "連結"])
    for p in patents:
        w.writerow([
            p.doc_id, p.title, p.abstract, "; ".join(p.applicants),
            "; ".join(p.inventors), "; ".join(p.ipc),
            p.app_date, p.pub_date, p.country, p.kind, p.source, p.url,
        ])
    return buf.getvalue()


def export_csv(patents: Sequence[Patent], path: str) -> str:
    """匯出專利清單為 CSV（Excel 可直接開啟，使用 UTF-8 BOM）。"""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        f.write(patents_csv_text(patents))
    return path
