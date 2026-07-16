"""Web 應用組裝與開發伺服器。

`WebApp` 是標準 WSGI 應用：組合路由（Controller）、設定與資料庫，
可用 `patentsearch serve` 直接啟動，也可掛到任何 WSGI 伺服器
（gunicorn、uWSGI…）之下。
"""

from __future__ import annotations

import socketserver
import threading
import traceback
from typing import Callable, Optional
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server

from patentsearch.config import ConfigError, load_config
from patentsearch.storage import Store
from patentsearch.web import http
from patentsearch.web.controllers import register_routes
from patentsearch.web.jobs import RunManager
from patentsearch.web.router import Router
from patentsearch.web.views.dashboard import error_page


class WebApp:
    """WSGI 應用（MVC 的組裝點）。"""

    def __init__(self, config_path: str, cfg: Optional[dict] = None):
        self.config_path = config_path
        self._fallback_cfg = cfg
        self.run_manager = RunManager(config_path)
        self.router = Router()
        register_routes(self.router)

    # ---- Controller 可用的資源 ----

    def cfg(self) -> dict:
        """每次請求都讀最新設定；讀取失敗時退回啟動時的設定。"""
        try:
            return load_config(self.config_path)
        except ConfigError:
            if self._fallback_cfg is not None:
                return self._fallback_cfg
            raise

    def store(self, cfg: dict) -> Store:
        # SQLite 連線不可跨執行緒共用，每個請求各開一條（開銷極小）
        return Store(cfg["storage"]["db_path"])

    # ---- WSGI 進入點 ----

    def __call__(self, environ, start_response):
        req = http.Request.from_environ(environ)
        matched = self.router.match(req.method, req.path)
        if matched is None:
            resp = http.html(
                error_page("404 找不到頁面", f"路徑 {req.path} 不存在。"),
                "404 Not Found")
        else:
            handler, params = matched
            req.params = params
            try:
                resp = handler(self, req)
            except Exception:  # noqa: BLE001 —— 單一請求失敗不可拖垮服務
                traceback.print_exc()
                resp = http.html(
                    error_page("500 伺服器錯誤",
                               "處理請求時發生錯誤，詳細訊息請見伺服器主控台。"),
                    "500 Internal Server Error")
        status, headers, body = resp.wsgi()
        start_response(status, headers)
        return body


class _ThreadingWSGIServer(socketserver.ThreadingMixIn, WSGIServer):
    daemon_threads = True


class _QuietHandler(WSGIRequestHandler):
    def log_message(self, fmt, *args):  # 靜音預設的逐請求記錄
        pass


def serve(config_path: str, cfg: dict, host: str = "127.0.0.1",
          port: int = 8000, with_scheduler: bool = False,
          log: Callable[[str], None] = print) -> None:
    """啟動 Web 平台（阻塞執行，Ctrl+C 停止）。"""
    app = WebApp(config_path, cfg)

    if with_scheduler:
        from patentsearch.notify import notify_all
        from patentsearch.scheduler import run_forever
        from patentsearch.service import run_all

        def job() -> None:
            current = load_config(config_path)
            results = run_all(current, log=log)
            notify_all(current.get("notify"), results, log=log)

        t = threading.Thread(
            target=run_forever, args=(cfg.get("schedule") or {}, job, log),
            daemon=True, name="scheduler")
        t.start()
        log("背景排程已啟動（依 config schedule 設定）。")

    httpd = make_server(host, port, app,
                        server_class=_ThreadingWSGIServer,
                        handler_class=_QuietHandler)
    shown_host = "localhost" if host in ("127.0.0.1", "0.0.0.0") else host
    log(f"Web 平台已啟動：http://{shown_host}:{port}/ （Ctrl+C 停止）")
    httpd.serve_forever()
