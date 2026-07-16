"""儀表板／執行紀錄／靜態資源／狀態 API 的 Controller。"""

from __future__ import annotations

from patentsearch.service import merged_topics
from patentsearch.web import http
from patentsearch.web.views import CSS
from patentsearch.web.views import dashboard as v


def index(app, req: http.Request) -> http.Response:
    cfg = app.cfg()
    with app.store(cfg) as store:
        topics = merged_topics(cfg, store)
        stats = {s["topic"]: s for s in store.topic_stats()}
        recent_runs = store.recent_runs(12)
        recent = store.recent_patents_all(8)
    enabled_sources = [name for name, scfg in cfg["sources"].items()
                       if scfg.get("enabled")]
    return http.html(v.dashboard(
        topics, stats, app.run_manager.status(), recent_runs, recent,
        enabled_sources,
        flash=req.query.get("msg", ""), error=req.query.get("err", ""),
    ))


def runs(app, req: http.Request) -> http.Response:
    cfg = app.cfg()
    with app.store(cfg) as store:
        rows = store.recent_runs(100)
    return http.html(v.runs_page(rows))


def api_status(app, req: http.Request) -> http.Response:
    return http.json(app.run_manager.status())


def stylesheet(app, req: http.Request) -> http.Response:
    return http.Response(
        CSS.encode("utf-8"), "200 OK",
        [("Content-Type", "text/css; charset=utf-8"),
         ("Cache-Control", "max-age=300")],
    )
