"""Controller 層：解析請求 → 呼叫 Service/Model → 選擇 View。"""

from __future__ import annotations

from patentsearch.web.controllers import dashboard, patents, topics
from patentsearch.web.router import Router


def register_routes(router: Router) -> None:
    router.add("GET", "/", dashboard.index)
    router.add("GET", "/runs", dashboard.runs)
    router.add("GET", "/api/status", dashboard.api_status)
    router.add("GET", "/static/style.css", dashboard.stylesheet)

    router.add("POST", "/topics", topics.create)
    router.add("GET", "/topics/{name}", topics.show)
    router.add("GET", "/topics/{name}/tree", topics.tree)
    router.add("POST", "/topics/{name}/run", topics.run_now)
    router.add("POST", "/topics/{name}/delete", topics.delete)

    router.add("GET", "/topics/{name}/patents", patents.index)
    router.add("GET", "/topics/{name}/export.csv", patents.export)
