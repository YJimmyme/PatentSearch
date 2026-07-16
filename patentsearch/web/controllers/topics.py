"""主題相關 Controller：檢視、建立、刪除、觸發檢索、技術樹。"""

from __future__ import annotations

import re

from patentsearch.analysis import analyze_topic
from patentsearch.service import build_topic_tree, find_topic
from patentsearch.web import http
from patentsearch.web.views import topic_url
from patentsearch.web.views import topic as v
from patentsearch.web.views.dashboard import error_page


def _not_found(name: str) -> http.Response:
    return http.html(error_page("404 找不到主題", f"沒有名為「{name}」的主題。"),
                     "404 Not Found")


def show(app, req: http.Request) -> http.Response:
    name = req.params["name"]
    cfg = app.cfg()
    with app.store(cfg) as store:
        topic = find_topic(cfg, store, name)
        if topic is None:
            return _not_found(name)
        patents = store.patents_for_topic(name)
        recent = store.recent_patents(name, 10)
    running = app.run_manager.is_running(name)
    flash = req.query.get("msg", "")
    error = req.query.get("err", "")
    if not patents:
        return http.html(v.empty_topic(topic, running=running,
                                       flash=flash, error=error))
    analysis = analyze_topic(
        name, patents, search_keywords=topic.get("keywords") or [],
        recent_years=int(cfg["report"].get("recent_years", 3)),
    )
    return http.html(v.overview(topic, analysis, recent, running=running,
                                flash=flash, error=error))


def tree(app, req: http.Request) -> http.Response:
    name = req.params["name"]
    cfg = app.cfg()
    with app.store(cfg) as store:
        topic = find_topic(cfg, store, name)
        if topic is None:
            return _not_found(name)
        patents = store.patents_for_topic(name)
    running = app.run_manager.is_running(name)
    if not patents:
        return http.html(v.empty_topic(topic, running=running))
    root = build_topic_tree(cfg, patents, list(topic.get("keywords") or []))
    return http.html(v.tree_page(topic, root, running=running))


def create(app, req: http.Request) -> http.Response:
    name = (req.form.get("name") or "").strip()
    raw_keywords = req.form.get("keywords") or ""
    keywords = [k.strip() for k in re.split(r"[,，;；\n]+", raw_keywords)
                if k.strip()]
    if not name or not keywords:
        return http.redirect("/?err=主題名稱與關鍵字皆為必填")
    sources = [s for s in req.form_lists.get("sources", []) if s]
    cfg = app.cfg()
    with app.store(cfg) as store:
        if find_topic(cfg, store, name) is not None:
            return http.redirect(f"/?err=主題「{name}」已存在")
        store.save_topic(name, keywords, sources or None)
    return http.redirect(f"/?msg=已建立主題「{name}」，可按「立即檢索」開始收集資料")


def delete(app, req: http.Request) -> http.Response:
    name = req.params["name"]
    cfg = app.cfg()
    with app.store(cfg) as store:
        topic = find_topic(cfg, store, name)
        if topic is None:
            return _not_found(name)
        if topic.get("origin") == "config":
            return http.redirect(f"/?err=「{name}」來自 config.yaml，請直接修改設定檔")
        store.delete_topic(name)
    return http.redirect(f"/?msg=已刪除主題「{name}」（已收錄的專利資料保留）")


def run_now(app, req: http.Request) -> http.Response:
    name = req.params["name"]
    cfg = app.cfg()
    with app.store(cfg) as store:
        topic = find_topic(cfg, store, name)
    if topic is None:
        return _not_found(name)
    started = app.run_manager.start(name)
    if started:
        return http.redirect(topic_url(name) + "?msg=已開始檢索，完成後頁面會自動更新")
    return http.redirect(topic_url(name) + "?err=此主題已在檢索中")
