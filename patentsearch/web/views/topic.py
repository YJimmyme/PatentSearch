"""主題分析頁與技術樹頁（View）。"""

from __future__ import annotations

from typing import Dict, List

from patentsearch.analysis.analyzer import TopicAnalysis
from patentsearch.analysis.tree import TreeNode
from patentsearch.models import IPC_SECTION_NAMES
from patentsearch.report import charts
from patentsearch.report.tree_report import render_tree_body
from patentsearch.web.views import (chips, esc, page, panel, patent_table,
                                    stat_card, topic_url)


def _tabs(name: str, active: str) -> str:
    items = [("總覽", topic_url(name), "overview"),
             ("技術樹", topic_url(name, "/tree"), "tree"),
             ("專利清單", topic_url(name, "/patents"), "patents")]
    links = "".join(
        f"<a href='{href}' class='{'active' if key == active else ''}'>"
        f"{esc(label)}</a>"
        for label, href, key in items
    )
    return f"<div class='tabs'>{links}</div>"


def _header(topic: dict, running: bool) -> str:
    name = topic["name"]
    run_btn = ("<button class='btn' disabled>檢索中…</button>" if running else
               f"<form class='inline' method='post' action='{topic_url(name, '/run')}'>"
               "<button class='btn primary' type='submit'>立即檢索</button></form>")
    export_btn = f"<a class='btn' href='{topic_url(name, '/export.csv')}'>匯出 CSV</a>"
    badge = ("<span class='badge run'><span class='pulse'></span>檢索中</span>"
             if running else "")
    return (
        f"<div style='display:flex;align-items:center;gap:12px;flex-wrap:wrap'>"
        f"<h1 class='page'>{esc(name)}</h1>{badge}"
        f"<span style='margin-left:auto;display:flex;gap:8px'>{run_btn}{export_btn}</span>"
        "</div>"
        f"<div class='sub'>{chips(topic.get('keywords') or [])}</div>"
    )


def overview(topic: dict, a: TopicAnalysis, recent_patents,
             running: bool = False, flash: str = "", error: str = "") -> str:
    name = topic["name"]
    lo, hi = a.year_range
    applicant_count = len({n for p in a.patents for n in p.applicants})

    cards = (
        "<div class='cards'>"
        + stat_card(a.total, "累計專利件數")
        + stat_card(applicant_count, "申請人數")
        + stat_card(f"{lo or '—'}–{hi or '—'}", "年度範圍")
        + stat_card(len([c for c, _ in a.countries if c != '未知']), "涵蓋國別")
        + "</div>"
    )

    years = sorted(set(a.trend_app) | set(a.trend_pub))
    trend_svg = charts.line_chart(
        years,
        {"申請年": [a.trend_app.get(y, 0) for y in years],
         "公開/公告年": [a.trend_pub.get(y, 0) for y in years]},
        width=1040,
    ) if years else "<p class='sub'>（無資料）</p>"

    section_items = [(IPC_SECTION_NAMES.get(c, c), v)
                     for c, v in a.ipc_section_dist]
    apps, ipcs, matrix = a.layout_matrix
    hs_years, hs_ipcs, hs_matrix = a.hotspot

    emerging_rows = "".join(
        f"<tr><td>{esc(code)}</td><td>{recent}</td><td>{prev}</td>"
        f"<td style='color:{'var(--bad)' if g > 0 else 'var(--muted)'};font-weight:600'>"
        f"{'▲' if g > 0 else '—'} {g * 100:+.0f}%</td></tr>"
        for code, recent, prev, g in a.emerging[:12]
    ) or "<tr><td colspan='4'>資料不足（需要兩個時間視窗）</td></tr>"
    emerging_table = (
        "<table class='data'><thead><tr><th>IPC</th><th>近期</th>"
        "<th>前期</th><th>成長率</th></tr></thead>"
        f"<tbody>{emerging_rows}</tbody></table>")

    body = (
        _header(topic, running)
        + _tabs(name, "overview")
        + cards
        + panel("年度申請／公開趨勢",
                "申請年反映研發投入節奏；公開/公告年受未公開黑箱期影響。",
                trend_svg)
        + "<div class='grid2'>"
        + panel("主要申請人（競爭者佈局）", "",
                charts.hbar_chart(a.applicants[:12], width=505))
        + panel("IPC 技術分類分布", "",
                charts.hbar_chart(a.ipc_dist[:12], width=505))
        + panel("熱門關鍵詞", "標題／摘要高頻技術用語（排除檢索關鍵字）。",
                charts.hbar_chart(a.keywords[:12], width=505, color="#7c3aed"))
        + panel("各國佈局", "",
                charts.hbar_chart(a.countries, width=505, color="#d97706")
                + "<h3 style='font-size:14px;margin:14px 0 6px'>IPC Section 大類</h3>"
                + charts.hbar_chart(section_items, width=505, color="#059669"))
        + "</div>"
        + panel("專利佈局矩陣（申請人 × IPC）",
                "各競爭者在各技術分類的著墨深淺；空白處可能是佈局缺口或迴避空間。",
                charts.heatmap(apps, ipcs, matrix, width=1040))
        + panel("技術熱點（年度 × IPC）",
                "顏色越深代表該年度該分類案件越多，可觀察熱區隨時間移動。",
                charts.heatmap(hs_years, hs_ipcs, hs_matrix, width=1040))
        + "<div class='grid2'>"
        + panel("新興技術（成長率）",
                "近年視窗相對前一視窗的 IPC 件數成長率。",
                emerging_table)
        + panel("主要發明人", "",
                charts.hbar_chart(a.inventors[:12], width=505))
        + "</div>"
        + panel("最新收錄", "最近入庫的案件。", patent_table(recent_patents))
    )
    return page(f"{name}｜分析", body, active="dash",
                flash=flash, error=error, poll=running)


def tree_page(topic: dict, root: TreeNode, running: bool = False) -> str:
    name = topic["name"]
    body = (
        _header(topic, running)
        + _tabs(name, "tree")
        + render_tree_body(root, open_depth=2)
    )
    return page(f"{name}｜技術樹", body, active="dash", poll=running)


def empty_topic(topic: dict, running: bool = False,
                flash: str = "", error: str = "") -> str:
    name = topic["name"]
    hint = ("正在檢索中，完成後本頁會自動更新。" if running else
            "尚無資料——按「立即檢索」開始第一次檢索。")
    body = (
        _header(topic, running)
        + _tabs(name, "overview")
        + f"<div class='panel'><h2>還沒有資料</h2><p class='desc'>{esc(hint)}</p></div>"
    )
    return page(f"{name}", body, active="dash",
                flash=flash, error=error, poll=running)
