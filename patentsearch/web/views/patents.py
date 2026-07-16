"""專利清單頁（View）：關鍵字／國別／來源／年度篩選與分頁。"""

from __future__ import annotations

from typing import Dict, List
from urllib.parse import urlencode

from patentsearch.web.views import esc, page, topic_url
from patentsearch.web.views.topic import _header, _tabs


def patents_page(topic: dict, patents: List, total: int, filters: Dict[str, str],
                 options: Dict[str, List[str]], page_no: int, per_page: int,
                 running: bool = False) -> str:
    name = topic["name"]
    pages = max(1, (total + per_page - 1) // per_page)

    body = (
        _header(topic, running)
        + _tabs(name, "patents")
        + "<div class='panel'>"
        + _filter_form(name, filters, options)
        + f"<p class='desc'>符合條件 {total} 件"
        + (f"（第 {page_no}/{pages} 頁）" if pages > 1 else "")
        + "</p>"
        + _table(patents)
        + _pager(name, filters, page_no, pages)
        + "</div>"
    )
    return page(f"{name}｜專利清單", body, active="dash", poll=running)


def _filter_form(name: str, f: Dict[str, str],
                 options: Dict[str, List[str]]) -> str:
    def select(field: str, label: str, values: List[str]) -> str:
        opts = "<option value=''>全部</option>" + "".join(
            f"<option value='{esc(v)}' {'selected' if f.get(field) == v else ''}>"
            f"{esc(v)}</option>"
            for v in values
        )
        return (f"<div class='field small'><label>{esc(label)}</label>"
                f"<select name='{field}'>{opts}</select></div>")

    return (
        f"<form method='get' action='{topic_url(name, '/patents')}'>"
        "<div class='filter-bar'>"
        "<div class='field grow'><label>關鍵字（號碼／名稱／摘要／申請人）</label>"
        f"<input type='text' name='q' value='{esc(f.get('q', ''))}' "
        "placeholder='輸入後按 Enter'></div>"
        + select("country", "國別", options.get("countries") or [])
        + select("source", "來源", options.get("sources") or [])
        + "<div class='field small'><label>年度起</label>"
        f"<input type='text' name='year_from' value='{esc(f.get('year_from', ''))}' "
        "placeholder='2018'></div>"
        "<div class='field small'><label>年度迄</label>"
        f"<input type='text' name='year_to' value='{esc(f.get('year_to', ''))}' "
        "placeholder='2026'></div>"
        "<div class='field'><button class='btn primary' type='submit'>篩選</button></div>"
        "</div></form>"
    )


def _table(patents: List) -> str:
    if not patents:
        return "<p class='desc'>沒有符合條件的案件。</p>"
    rows = []
    for p in patents:
        link = (f"<a href='{esc(p.url)}' target='_blank'>{esc(p.doc_id)}</a>"
                if p.url else esc(p.doc_id))
        abstract = (p.abstract or "")[:80]
        rows.append(
            f"<tr><td>{link}</td>"
            f"<td><div>{esc(p.title) or '（無標題）'}</div>"
            f"<div style='color:var(--muted);font-size:12px'>{esc(abstract)}"
            f"{'…' if len(p.abstract or '') > 80 else ''}</div></td>"
            f"<td>{esc('; '.join(p.applicants[:2]))}</td>"
            f"<td>{esc('; '.join(p.ipc[:3]))}</td>"
            f"<td>{esc(p.app_date or p.pub_date)}</td>"
            f"<td>{esc(p.country)}</td><td>{esc(p.source)}</td></tr>"
        )
    return ("<table class='data'><thead><tr><th>號碼</th><th>名稱／摘要</th>"
            "<th>申請人</th><th>IPC</th><th>日期</th><th>國別</th><th>來源</th>"
            f"</tr></thead><tbody>{''.join(rows)}</tbody></table>")


def _pager(name: str, filters: Dict[str, str], page_no: int, pages: int) -> str:
    if pages <= 1:
        return ""
    def url(n: int) -> str:
        qs = {k: v for k, v in filters.items() if v}
        qs["page"] = str(n)
        return f"{topic_url(name, '/patents')}?{urlencode(qs)}"

    parts = ["<div class='pager'>"]
    if page_no > 1:
        parts.append(f"<a href='{url(page_no - 1)}'>‹ 上一頁</a>")
    parts.append(f"<span>第 {page_no} / {pages} 頁</span>")
    if page_no < pages:
        parts.append(f"<a href='{url(page_no + 1)}'>下一頁 ›</a>")
    parts.append("</div>")
    return "".join(parts)
