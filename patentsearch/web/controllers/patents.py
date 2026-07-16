"""專利清單與 CSV 匯出 Controller。"""

from __future__ import annotations

from patentsearch.report.html_report import patents_csv_text
from patentsearch.service import find_topic, safe_name
from patentsearch.web import http
from patentsearch.web.views import patents as v
from patentsearch.web.controllers.topics import _not_found

PER_PAGE = 50


def index(app, req: http.Request) -> http.Response:
    name = req.params["name"]
    cfg = app.cfg()
    filters = {
        "q": (req.query.get("q") or "").strip(),
        "country": (req.query.get("country") or "").strip(),
        "source": (req.query.get("source") or "").strip(),
        "year_from": (req.query.get("year_from") or "").strip(),
        "year_to": (req.query.get("year_to") or "").strip(),
    }
    try:
        page_no = max(1, int(req.query.get("page") or 1))
    except ValueError:
        page_no = 1
    with app.store(cfg) as store:
        topic = find_topic(cfg, store, name)
        if topic is None:
            return _not_found(name)
        patents, total = store.query_patents(
            name, limit=PER_PAGE, offset=(page_no - 1) * PER_PAGE, **filters)
        options = store.filter_options(name)
    running = app.run_manager.is_running(name)
    return http.html(v.patents_page(topic, patents, total, filters, options,
                                    page_no, PER_PAGE, running=running))


def export(app, req: http.Request) -> http.Response:
    name = req.params["name"]
    cfg = app.cfg()
    with app.store(cfg) as store:
        topic = find_topic(cfg, store, name)
        if topic is None:
            return _not_found(name)
        patents = store.patents_for_topic(name)
    content = "\ufeff" + patents_csv_text(patents)   # BOM 讓 Excel 正確辨識
    return http.file_download(content.encode("utf-8"),
                              f"patents_{safe_name(name)}.csv")
