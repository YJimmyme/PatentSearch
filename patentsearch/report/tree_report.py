"""技術樹 HTML 報告：決策樹式逐層展開的互動頁面。

使用原生 <details>/<summary> 折疊節點，不需要任何 JavaScript，
單檔離線可開。每個節點顯示：限縮條件、件數與佔比長條、
節點內熱門關鍵詞、主要申請人，以及依重要度排序的代表專利。
"""

from __future__ import annotations

import html
import os
import re
from datetime import datetime
from typing import Optional

from patentsearch.analysis.tree import TreeNode

# 節點本身的樣式（獨立報告與 Web 平台共用）
NODE_CSS = """
.howto { background:var(--card); border:1px solid var(--line); border-radius:10px;
  padding:14px 18px; font-size:13px; color:var(--muted); margin-bottom:18px; }
.howto b { color:var(--ink); }
details.node { background:var(--card); border:1px solid var(--line);
  border-radius:10px; margin:8px 0; padding:0; }
details.node > summary { list-style:none; cursor:pointer; padding:10px 14px;
  display:flex; align-items:center; gap:10px; flex-wrap:wrap; }
details.node > summary::-webkit-details-marker { display:none; }
details.node > summary::before { content:"▸"; color:var(--muted);
  transition:transform .15s; }
details.node[open] > summary::before { transform:rotate(90deg); }
details.node.leaf > summary::before { content:"•"; }
.dim { font-size:11px; color:var(--accent); background:#eff6ff;
  border-radius:6px; padding:2px 7px; white-space:nowrap; }
.lbl { font-weight:700; }
.cnt { color:var(--muted); font-size:13px; white-space:nowrap; }
.bar { flex:1 1 90px; height:8px; background:#f1f5f9; border-radius:4px;
  min-width:60px; overflow:hidden; }
.bar i { display:block; height:100%; background:var(--bar); border-radius:4px; }
.kw { font-size:12px; color:var(--muted); }
.body { padding:2px 14px 12px 34px; }
.info { font-size:12.5px; color:var(--muted); margin:2px 0 8px; }
table.key { border-collapse:collapse; width:100%; font-size:13px; margin:4px 0 8px; }
table.key th, table.key td { border-bottom:1px solid var(--line);
  padding:5px 8px; text-align:left; vertical-align:top; }
table.key th { background:#f9fafb; font-weight:600; white-space:nowrap; }
.score { color:var(--accent); font-weight:600; white-space:nowrap; }
"""

# 獨立報告頁的外框樣式
_CSS = """
:root { --ink:#1f2937; --muted:#6b7280; --line:#e5e7eb; --bg:#f3f4f6;
        --card:#ffffff; --accent:#2563eb; --bar:#93c5fd; }
* { box-sizing:border-box; }
body { margin:0; background:var(--bg); color:var(--ink);
  font-family:'Noto Sans TC','Microsoft JhengHei','PingFang TC','Segoe UI',sans-serif; }
.wrap { max-width:960px; margin:0 auto; padding:24px 16px 64px; }
h1 { font-size:24px; margin:0 0 4px; }
.meta { color:var(--muted); font-size:14px; margin-bottom:16px; }
a { color:var(--accent); text-decoration:none; }
a:hover { text-decoration:underline; }
footer { color:var(--muted); font-size:12px; text-align:center; margin-top:32px; }
""" + NODE_CSS


def _e(s) -> str:
    return html.escape(str(s if s is not None else ""))


def render_tree_body(root: TreeNode, open_depth: int = 1) -> str:
    """技術樹主體（使用說明 + 折疊節點），供獨立報告與 Web 平台共用。"""
    return (
        "<div class='howto'><b>怎麼用：</b>由上往下逐層點開節點，每往下一層"
        "條件就更限縮（IPC 大類 → 類 → 次類 → 主目 → 關鍵詞），"
        "節點內的「代表專利」依重要度排序——"
        "<b>評分 = 關鍵詞命中（標題 ×3／摘要 ×1）＋ 已公告 +2 ＋ "
        "新近度 0~3 ＋ IPC 廣度 ≤3</b>。"
        "一路展開到葉節點，就是這條技術路徑上最關鍵的少數案件。</div>"
        + _render_node(root, open_depth=open_depth)
    )


def render_tree_html(topic: str, root: TreeNode,
                     generated_at: Optional[datetime] = None,
                     back_href: Optional[str] = None) -> str:
    now = generated_at or datetime.now()
    back = (f"｜<a href='{_e(back_href)}'>回到分析報告</a>"
            if back_href else "")
    return "".join([
        "<!DOCTYPE html><html lang='zh-Hant'><head><meta charset='utf-8'>",
        "<meta name='viewport' content='width=device-width, initial-scale=1'>",
        f"<title>技術樹：{_e(topic)}</title><style>{_CSS}</style></head>",
        "<body><div class='wrap'>",
        f"<h1>技術樹：{_e(topic)}</h1>",
        f"<div class='meta'>產生時間 {now:%Y-%m-%d %H:%M}｜"
        f"共 {root.count} 件{back}</div>",
        render_tree_body(root),
        "<footer>由 patentsearch 自動產生｜分類依各案第一個 IPC（主分類）"
        "歸類，「其他」為件數過少的合併群</footer>",
        "</div></body></html>",
    ])


def _render_node(node: TreeNode, open_depth: int = 1) -> str:
    leaf = node.is_leaf()
    open_attr = " open" if node.depth < open_depth else ""
    kw_text = "｜".join(f"{t} ×{c}" for t, c in node.keywords[:3])
    share_pct = f"{node.share * 100:.0f}%"
    bar_w = max(2, node.share * 100)

    summary = (
        f"<summary><span class='dim'>{_e(node.dimension)}</span>"
        f"<span class='lbl'>{_e(node.label)}</span>"
        f"<span class='cnt'>{node.count} 件（{share_pct}）</span>"
        f"<span class='bar'><i style='width:{bar_w:.0f}%'></i></span>"
        + (f"<span class='kw'>{_e(kw_text)}</span>" if kw_text else "")
        + "</summary>"
    )

    applicants = "、".join(f"{a}（{c}）" for a, c in node.top_applicants)
    path = " › ".join(node.path) if node.path else "（根節點）"
    info = (f"<div class='info'>路徑：{_e(path)}"
            + (f"｜主要申請人:{_e(applicants)}" if applicants else "")
            + "</div>")

    rows = "".join(
        f"<tr><td>{_link(p)}</td><td>{_e(p.title) or '（無標題）'}</td>"
        f"<td>{_e('; '.join(p.applicants[:2]))}</td>"
        f"<td>{_e(p.app_date or p.pub_date)}</td>"
        f"<td class='score'>{score:g}</td></tr>"
        for p, score in node.key_patents
    )
    key_table = (
        "<table class='key'><thead><tr><th>代表專利</th><th>名稱</th>"
        "<th>申請人</th><th>日期</th><th>評分</th></tr></thead>"
        f"<tbody>{rows}</tbody></table>"
    ) if rows else ""

    children = "".join(_render_node(c, open_depth) for c in node.children)
    return (f"<details class='node{' leaf' if leaf else ''}'{open_attr}>"
            f"{summary}<div class='body'>{info}{key_table}{children}</div>"
            "</details>")


def _link(p) -> str:
    if p.url:
        return f"<a href='{_e(p.url)}' target='_blank'>{_e(p.doc_id)}</a>"
    return _e(p.doc_id)


def _safe_name(name: str) -> str:
    return re.sub(r"[^\w一-鿿-]+", "_", name).strip("_") or "topic"


def write_tree_report(topic: str, root: TreeNode, output_dir: str,
                      back_href: Optional[str] = None) -> str:
    """輸出技術樹 HTML，回傳檔案路徑（固定檔名，每次覆寫）。"""
    os.makedirs(output_dir, exist_ok=True)
    path = os.path.join(output_dir, f"tree_{_safe_name(topic)}.html")
    content = render_tree_html(topic, root, back_href=back_href)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    return path
