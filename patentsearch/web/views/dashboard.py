"""儀表板與執行紀錄頁面（View）。"""

from __future__ import annotations

from typing import Dict, List

from patentsearch.web.views import (chips, esc, page, panel, patent_table,
                                    stat_card, topic_url)


def dashboard(topics: List[dict], stats_by_topic: Dict[str, dict],
              run_status: Dict[str, dict], recent_runs: List[dict],
              recent_patents, source_names: List[str],
              flash: str = "", error: str = "") -> str:
    total = sum(s.get("total", 0) for s in stats_by_topic.values())
    any_running = any(v.get("state") == "running"
                      for v in run_status.values())

    cards = (
        "<div class='cards'>"
        + stat_card(len(topics), "監控主題")
        + stat_card(total, "累計專利")
        + stat_card(sum(1 for v in run_status.values()
                        if v.get("state") == "running"), "執行中工作")
        + stat_card(len(recent_runs), "近期執行次數")
        + "</div>"
    )

    topic_cards = "".join(
        _topic_card(t, stats_by_topic.get(t["name"], {}),
                    run_status.get(t["name"], {}))
        for t in topics
    ) or "<p class='sub'>尚無主題——用下方表單新增第一個檢索主題。</p>"

    src_options = "".join(
        f"<label style='margin-right:14px;font-size:13.5px'>"
        f"<input type='checkbox' name='sources' value='{esc(s)}'> {esc(s)}</label>"
        for s in source_names
    )
    new_topic_form = panel(
        "新增檢索主題", "關鍵字以逗號分隔（OR 關係）；不勾來源則使用所有已啟用來源。",
        "<form method='post' action='/topics'>"
        "<div class='filter-bar'>"
        "<div class='field grow'><label>主題名稱</label>"
        "<input type='text' name='name' required placeholder='例：固態電池'></div>"
        "<div class='field grow' style='flex:2 1 320px'><label>關鍵字</label>"
        "<input type='text' name='keywords' required "
        "placeholder='例：固態電池, solid state battery'></div>"
        "</div>"
        f"<div class='field'><label>指定來源（可不勾）</label>{src_options}</div>"
        "<button class='btn primary' type='submit'>建立主題</button>"
        "</form>",
    )

    runs_body = _runs_table(recent_runs[:8])
    latest = panel("最新收錄", "所有主題最近入庫的案件。",
                   patent_table(recent_patents))

    body = (
        "<h1 class='page'>儀表板</h1>"
        "<div class='sub'>定期專利檢索與分析平台——選擇主題查看佈局分析與技術樹</div>"
        + cards
        + f"<div class='topics'>{topic_cards}</div>"
        + new_topic_form
        + "<div class='grid2'>"
        + panel("最近執行", "", runs_body)
        + latest
        + "</div>"
    )
    return page("儀表板", body, active="dash", flash=flash, error=error,
                poll=any_running)


def _topic_card(topic: dict, stats: dict, status: dict) -> str:
    name = topic["name"]
    running = status.get("state") == "running"
    badge = ("<span class='badge run'><span class='pulse'></span>檢索中</span>"
             if running else
             f"<span class='badge {'config' if topic.get('origin') == 'config' else 'web'}'>"
             f"{'設定檔' if topic.get('origin') == 'config' else 'Web 建立'}</span>")
    total = stats.get("total", 0)
    span = ""
    if stats.get("earliest"):
        span = f"｜{stats['earliest'][:4]}–{(stats.get('latest') or '')[:4]}"
    err = status.get("error")
    err_html = (f"<div style='color:var(--bad);font-size:12.5px'>⚠ {esc(err[:90])}</div>"
                if err and status.get("state") == "error" else "")

    run_btn = ("<button class='btn' disabled>檢索中…</button>" if running else
               f"<form class='inline' method='post' action='{topic_url(name, '/run')}'>"
               "<button class='btn primary' type='submit'>立即檢索</button></form>")
    delete_btn = ""
    if topic.get("origin") != "config":
        delete_btn = (
            f"<form class='inline' method='post' "
            f"action='{topic_url(name, '/delete')}' "
            "onsubmit=\"return confirm('確定刪除此主題？（已收錄的專利資料會保留）')\">"
            "<button class='btn danger' type='submit'>刪除</button></form>")

    return (
        "<div class='topic-card'>"
        f"<div class='name'><a href='{topic_url(name)}'>{esc(name)}</a> {badge}</div>"
        + chips(topic.get("keywords") or [])
        + f"<div class='stats'>累計 <b>{total}</b> 件{esc(span)}</div>"
        + err_html
        + "<div class='actions'>"
        + f"<a class='btn' href='{topic_url(name)}'>分析</a>"
        + f"<a class='btn' href='{topic_url(name, '/tree')}'>技術樹</a>"
        + f"<a class='btn' href='{topic_url(name, '/patents')}'>專利清單</a>"
        + run_btn + delete_btn
        + "</div></div>"
    )


def _runs_table(runs: List[dict]) -> str:
    if not runs:
        return "<p class='sub'>尚無執行紀錄。</p>"
    rows = "".join(
        f"<tr><td>{esc(r['ran_at'][:16].replace('T', ' '))}</td>"
        f"<td>{esc(r['topic'])}</td><td>{esc(r['source'])}</td>"
        f"<td>{r['fetched']}</td><td>{r['new_count']}</td>"
        f"<td>{'✅' if r['ok'] else '<span class=badge err>失敗</span> ' + esc((r['message'] or '')[:60])}</td></tr>"
        for r in runs
    )
    return ("<table class='data'><thead><tr><th>時間</th><th>主題</th>"
            "<th>來源</th><th>取得</th><th>新增</th><th>狀態</th></tr></thead>"
            f"<tbody>{rows}</tbody></table>")


def runs_page(runs: List[dict]) -> str:
    body = ("<h1 class='page'>執行紀錄</h1>"
            "<div class='sub'>每次檢索的來源、查詢與結果</div>"
            + panel("", "", _runs_table(runs)))
    return page("執行紀錄", body, active="runs")


def error_page(status: str, message: str) -> str:
    body = (f"<h1 class='page'>{esc(status)}</h1>"
            f"<div class='sub'>{esc(message)}</div>"
            "<a class='btn' href='/'>回儀表板</a>")
    return page(status, body)
