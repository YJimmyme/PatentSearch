"""View 層：純函式（資料 → HTML），不碰資料庫與 HTTP。

`page()` 是共用版面（導覽列、訊息橫幅、輪詢腳本），
各頁面視圖在 dashboard / topic / patents 模組中。
"""

from __future__ import annotations

import html as _html
from typing import Iterable, Optional
from urllib.parse import quote

from patentsearch.report.tree_report import NODE_CSS


def esc(s) -> str:
    return _html.escape(str(s if s is not None else ""))


def topic_url(name: str, suffix: str = "") -> str:
    return f"/topics/{quote(str(name), safe='')}{suffix}"


CSS = """
:root {
  --ink:#111827; --muted:#6b7280; --line:#e5e7eb; --bg:#f1f5f9;
  --card:#ffffff; --accent:#2563eb; --accent-ink:#1e40af; --bar:#93c5fd;
  --ok:#059669; --warn:#d97706; --bad:#dc2626;
}
* { box-sizing:border-box; }
html, body { margin:0; padding:0; }
body { background:var(--bg); color:var(--ink); font-size:15px;
  font-family:'Noto Sans TC','Microsoft JhengHei','PingFang TC','Segoe UI',sans-serif; }
a { color:var(--accent); text-decoration:none; }
a:hover { text-decoration:underline; }

/* ---- 導覽列 ---- */
nav.top { background:linear-gradient(90deg,#1e3a8a,#2563eb); color:#fff;
  position:sticky; top:0; z-index:10; box-shadow:0 1px 6px rgba(30,58,138,.35); }
nav.top .inner { max-width:1140px; margin:0 auto; padding:0 20px;
  display:flex; align-items:center; gap:24px; height:56px; }
nav.top .brand { font-size:17px; font-weight:700; color:#fff; letter-spacing:.5px; }
nav.top .brand:hover { text-decoration:none; }
nav.top .links { display:flex; gap:4px; margin-left:auto; }
nav.top .links a { color:#dbeafe; padding:6px 14px; border-radius:8px;
  font-size:14px; }
nav.top .links a:hover { background:rgba(255,255,255,.14); color:#fff;
  text-decoration:none; }
nav.top .links a.active { background:rgba(255,255,255,.2); color:#fff;
  font-weight:600; }

.container { max-width:1140px; margin:0 auto; padding:26px 20px 70px; }
h1.page { font-size:24px; margin:0 0 2px; }
.sub { color:var(--muted); font-size:14px; margin-bottom:18px; }

/* ---- 訊息橫幅 ---- */
.flash { border-radius:10px; padding:10px 16px; margin-bottom:16px;
  font-size:14px; border:1px solid; }
.flash.ok { background:#ecfdf5; border-color:#a7f3d0; color:#065f46; }
.flash.err { background:#fef2f2; border-color:#fecaca; color:#991b1b; }

/* ---- 卡片與統計 ---- */
.cards { display:grid; grid-template-columns:repeat(auto-fit,minmax(160px,1fr));
  gap:14px; margin:0 0 22px; }
.stat { background:var(--card); border:1px solid var(--line); border-radius:12px;
  padding:16px 18px; box-shadow:0 1px 2px rgba(15,23,42,.04); }
.stat .num { font-size:28px; font-weight:800; color:var(--accent-ink);
  line-height:1.1; }
.stat .lbl { font-size:13px; color:var(--muted); margin-top:4px; }

.panel { background:var(--card); border:1px solid var(--line); border-radius:12px;
  padding:20px 22px; margin:0 0 18px; box-shadow:0 1px 2px rgba(15,23,42,.04);
  overflow-x:auto; }
.panel h2 { font-size:17px; margin:0 0 4px; }
.panel p.desc { color:var(--muted); font-size:13px; margin:0 0 14px; }
.grid2 { display:grid; grid-template-columns:1fr 1fr; gap:18px; }
@media (max-width:900px){ .grid2 { grid-template-columns:1fr; } }

/* ---- 主題卡 ---- */
.topics { display:grid; grid-template-columns:repeat(auto-fill,minmax(330px,1fr));
  gap:16px; margin-bottom:22px; }
.topic-card { background:var(--card); border:1px solid var(--line);
  border-radius:12px; padding:18px 20px; display:flex; flex-direction:column;
  gap:10px; box-shadow:0 1px 2px rgba(15,23,42,.04);
  transition:box-shadow .15s, transform .15s; }
.topic-card:hover { box-shadow:0 6px 18px rgba(15,23,42,.10);
  transform:translateY(-1px); }
.topic-card .name { font-size:17px; font-weight:700; }
.topic-card .name a { color:var(--ink); }
.topic-card .stats { color:var(--muted); font-size:13px; }
.topic-card .actions { display:flex; gap:8px; flex-wrap:wrap; margin-top:auto; }

/* ---- 按鈕、chips、標籤 ---- */
.btn { display:inline-block; border:1px solid var(--line); background:#fff;
  color:var(--ink); border-radius:8px; padding:6px 14px; font-size:13.5px;
  cursor:pointer; font-family:inherit; }
.btn:hover { border-color:var(--accent); color:var(--accent);
  text-decoration:none; }
.btn.primary { background:var(--accent); border-color:var(--accent);
  color:#fff; font-weight:600; }
.btn.primary:hover { background:var(--accent-ink); color:#fff; }
.btn.danger:hover { border-color:var(--bad); color:var(--bad); }
.btn[disabled] { opacity:.5; cursor:default; }
form.inline { display:inline; }

.chips { display:flex; flex-wrap:wrap; gap:6px; }
.chip { background:#eff6ff; color:var(--accent-ink); border-radius:999px;
  padding:2px 11px; font-size:12.5px; }
.badge { border-radius:6px; padding:2px 9px; font-size:12px; font-weight:600; }
.badge.config { background:#f3f4f6; color:#4b5563; }
.badge.web { background:#ecfdf5; color:#065f46; }
.badge.run { background:#fef3c7; color:#92400e; }
.badge.err { background:#fef2f2; color:#991b1b; }
.pulse { display:inline-block; width:8px; height:8px; border-radius:50%;
  background:var(--warn); margin-right:5px; animation:pulse 1.2s infinite; }
@keyframes pulse { 0%,100%{opacity:1} 50%{opacity:.25} }

/* ---- 頁籤 ---- */
.tabs { display:flex; gap:2px; border-bottom:2px solid var(--line);
  margin-bottom:18px; flex-wrap:wrap; }
.tabs a { padding:9px 18px; color:var(--muted); font-size:14.5px;
  border-bottom:2px solid transparent; margin-bottom:-2px; }
.tabs a:hover { color:var(--accent); text-decoration:none; }
.tabs a.active { color:var(--accent); border-color:var(--accent);
  font-weight:600; }

/* ---- 表格 ---- */
table.data { border-collapse:collapse; width:100%; font-size:13.5px; }
table.data th, table.data td { border-bottom:1px solid var(--line);
  padding:7px 10px; text-align:left; vertical-align:top; }
table.data th { background:#f8fafc; white-space:nowrap; font-weight:600; }
table.data tr:hover td { background:#f8fafc; }

/* ---- 表單 ---- */
.field { margin-bottom:12px; }
.field label { display:block; font-size:13px; color:var(--muted);
  margin-bottom:4px; }
input[type=text], select { border:1px solid var(--line); border-radius:8px;
  padding:8px 12px; font-size:14px; font-family:inherit; width:100%;
  background:#fff; color:var(--ink); }
input[type=text]:focus, select:focus { outline:2px solid #bfdbfe;
  border-color:var(--accent); }
.filter-bar { display:flex; gap:10px; flex-wrap:wrap; align-items:end;
  margin-bottom:14px; }
.filter-bar .field { margin:0; }
.filter-bar .field.grow { flex:1 1 220px; }
.filter-bar .field.small { width:130px; }

.pager { display:flex; gap:6px; align-items:center; margin-top:14px;
  font-size:13.5px; color:var(--muted); }
.pager a { padding:4px 10px; border:1px solid var(--line); border-radius:6px; }

footer.site { text-align:center; color:var(--muted); font-size:12.5px;
  padding:20px 0 30px; }
""" + NODE_CSS

_POLL_JS = """
<script>
(function () {
  async function poll() {
    try {
      const r = await fetch('/api/status');
      const s = await r.json();
      const running = Object.values(s).some(v => v.state === 'running');
      if (!running) { location.reload(); return; }
    } catch (e) { /* 服務重啟中，稍後再試 */ }
    setTimeout(poll, 2500);
  }
  setTimeout(poll, 2500);
})();
</script>
"""

_NAV = [("儀表板", "/", "dash"), ("執行紀錄", "/runs", "runs")]


def page(title: str, body: str, active: str = "",
         flash: Optional[str] = None, error: Optional[str] = None,
         poll: bool = False) -> str:
    links = "".join(
        f"<a href='{href}' class='{'active' if key == active else ''}'>"
        f"{esc(label)}</a>"
        for label, href, key in _NAV
    )
    banners = ""
    if flash:
        banners += f"<div class='flash ok'>{esc(flash)}</div>"
    if error:
        banners += f"<div class='flash err'>{esc(error)}</div>"
    return (
        "<!DOCTYPE html><html lang='zh-Hant'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width, initial-scale=1'>"
        f"<title>{esc(title)}｜PatentSearch</title>"
        "<link rel='stylesheet' href='/static/style.css'></head><body>"
        "<nav class='top'><div class='inner'>"
        "<a class='brand' href='/'>🔍 PatentSearch 專利情報平台</a>"
        f"<div class='links'>{links}</div></div></nav>"
        f"<div class='container'>{banners}{body}</div>"
        "<footer class='site'>patentsearch｜資料僅供研究參考，"
        "權利範圍以各專利局公告為準</footer>"
        f"{_POLL_JS if poll else ''}"
        "</body></html>"
    )


def stat_card(num, label: str) -> str:
    return (f"<div class='stat'><div class='num'>{esc(num)}</div>"
            f"<div class='lbl'>{esc(label)}</div></div>")


def chips(items: Iterable[str]) -> str:
    inner = "".join(f"<span class='chip'>{esc(i)}</span>" for i in items)
    return f"<div class='chips'>{inner}</div>"


def panel(title: str, desc: str, body: str) -> str:
    d = f"<p class='desc'>{esc(desc)}</p>" if desc else ""
    return f"<div class='panel'><h2>{esc(title)}</h2>{d}{body}</div>"


def patent_table(patents, show_topic: bool = False) -> str:
    if not patents:
        return "<p class='desc' style='color:var(--muted)'>（無資料）</p>"
    head = "<th>號碼</th><th>名稱</th><th>申請人</th><th>IPC</th><th>日期</th><th>國別</th>"
    rows = []
    for p in patents:
        link = (f"<a href='{esc(p.url)}' target='_blank'>{esc(p.doc_id)}</a>"
                if p.url else esc(p.doc_id))
        rows.append(
            f"<tr><td>{link}</td><td>{esc(p.title) or '（無標題）'}</td>"
            f"<td>{esc('; '.join(p.applicants[:2]))}</td>"
            f"<td>{esc('; '.join(p.ipc[:3]))}</td>"
            f"<td>{esc(p.app_date or p.pub_date)}</td>"
            f"<td>{esc(p.country)}</td></tr>"
        )
    return (f"<table class='data'><thead><tr>{head}</tr></thead>"
            f"<tbody>{''.join(rows)}</tbody></table>")
