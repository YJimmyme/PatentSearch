"""Web 平台（MVC）測試：以 WSGI 介面直接呼叫應用，不需啟動伺服器。"""

import io
import os
import tempfile
import unittest
from urllib.parse import quote, urlencode

from patentsearch.web.app import WebApp
from patentsearch.web.router import Router

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SAMPLE = os.path.join(REPO_ROOT, "examples", "sample_patents.json")

CONFIG_TPL = """\
storage:
  db_path: {tmp}/data/patents.db
report:
  output_dir: {tmp}/reports
sources:
  localjson:
    enabled: true
    path: {sample}
topics:
  - name: 太陽能電池
    keywords: ["太陽能", "solar", "photovoltaic", "perovskite"]
"""


def call(app, method, path, data=None, query=""):
    """極簡 WSGI 測試客戶端，回傳 (status, headers_dict, body_text)。"""
    body = urlencode(data or {}).encode("utf-8") if data else b""
    # 模擬真實伺服器：URL 百分號解碼後以 latin-1 呈現 PATH_INFO
    raw_path = quote(path, safe="/")
    from urllib.parse import unquote
    path_info = unquote(raw_path, encoding="latin-1")
    environ = {
        "REQUEST_METHOD": method,
        "PATH_INFO": path_info,
        "QUERY_STRING": query,
        "CONTENT_LENGTH": str(len(body)),
        "CONTENT_TYPE": "application/x-www-form-urlencoded",
        "wsgi.input": io.BytesIO(body),
    }
    captured = {}

    def start_response(status, headers):
        captured["status"] = status
        captured["headers"] = dict(headers)

    chunks = app(environ, start_response)
    text = b"".join(chunks).decode("utf-8")
    return captured["status"], captured["headers"], text


class WebTestBase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg_path = os.path.join(self.tmp.name, "config.yaml")
        with open(self.cfg_path, "w", encoding="utf-8") as f:
            f.write(CONFIG_TPL.format(tmp=self.tmp.name, sample=SAMPLE))
        self.app = WebApp(self.cfg_path)

    def tearDown(self):
        self.tmp.cleanup()

    def run_topic(self, name="太陽能電池"):
        status, headers, _ = call(self.app, "POST",
                                  f"/topics/{name}/run")
        self.assertEqual(status, "303 See Other")
        self.app.run_manager.wait(name, timeout=60)


class TestRouter(unittest.TestCase):
    def test_patterns(self):
        r = Router()
        r.add("GET", "/topics/{name}/patents", lambda a, q: None)
        handler, params = r.match("GET", "/topics/太陽能/patents")
        self.assertEqual(params, {"name": "太陽能"})
        self.assertIsNone(r.match("POST", "/topics/x/patents"))
        self.assertIsNone(r.match("GET", "/nope"))


class TestPages(WebTestBase):
    def test_dashboard(self):
        status, _, body = call(self.app, "GET", "/")
        self.assertEqual(status, "200 OK")
        self.assertIn("儀表板", body)
        self.assertIn("太陽能電池", body)      # config 主題出現
        self.assertIn("新增檢索主題", body)

    def test_stylesheet_and_404(self):
        status, headers, body = call(self.app, "GET", "/static/style.css")
        self.assertEqual(status, "200 OK")
        self.assertIn("text/css", headers["Content-Type"])
        status, _, body = call(self.app, "GET", "/no/such/page")
        self.assertEqual(status, "404 Not Found")

    def test_empty_topic_page(self):
        status, _, body = call(self.app, "GET", "/topics/太陽能電池")
        self.assertEqual(status, "200 OK")
        self.assertIn("還沒有資料", body)

    def test_unknown_topic(self):
        status, _, body = call(self.app, "GET", "/topics/不存在")
        self.assertEqual(status, "404 Not Found")


class TestRunAndAnalysis(WebTestBase):
    def test_full_flow(self):
        self.run_topic()
        status = self.app.run_manager.status()["太陽能電池"]
        self.assertEqual(status["state"], "done", status.get("error"))
        self.assertGreater(status["result"]["total"], 0)

        # 分析頁
        s, _, body = call(self.app, "GET", "/topics/太陽能電池")
        self.assertEqual(s, "200 OK")
        for section in ["專利佈局矩陣", "技術熱點", "主要申請人", "新興技術"]:
            self.assertIn(section, body)

        # 技術樹頁
        s, _, body = call(self.app, "GET", "/topics/太陽能電池/tree")
        self.assertEqual(s, "200 OK")
        self.assertIn("details", body)
        self.assertIn("代表專利", body)

        # 專利清單 + 篩選
        s, _, body = call(self.app, "GET", "/topics/太陽能電池/patents")
        self.assertEqual(s, "200 OK")
        self.assertIn("符合條件", body)
        s, _, body = call(self.app, "GET", "/topics/太陽能電池/patents",
                          query="q=鈣鈦礦")
        self.assertEqual(s, "200 OK")
        self.assertIn("鈣鈦礦", body)

        # CSV 匯出
        s, headers, body = call(self.app, "GET", "/topics/太陽能電池/export.csv")
        self.assertEqual(s, "200 OK")
        self.assertIn("text/csv", headers["Content-Type"])
        self.assertIn("號碼", body)

        # 狀態 API
        s, headers, body = call(self.app, "GET", "/api/status")
        self.assertEqual(s, "200 OK")
        self.assertIn("done", body)

    def test_duplicate_run_rejected(self):
        self.assertTrue(self.app.run_manager.start("太陽能電池"))
        self.assertFalse(self.app.run_manager.start("太陽能電池"))
        self.app.run_manager.wait("太陽能電池", timeout=60)


class TestTopicCrud(WebTestBase):
    def test_create_and_delete(self):
        s, headers, _ = call(self.app, "POST", "/topics",
                             data={"name": "鈣鈦礦",
                                   "keywords": "鈣鈦礦, perovskite"})
        self.assertEqual(s, "303 See Other")
        s, _, body = call(self.app, "GET", "/")
        self.assertIn("鈣鈦礦", body)
        self.assertIn("Web 建立", body)

        # 同名重複 → 擋下
        s, headers, _ = call(self.app, "POST", "/topics",
                             data={"name": "鈣鈦礦", "keywords": "x"})
        self.assertIn("err=", headers["Location"])

        # 刪除 web 主題
        s, _, _ = call(self.app, "POST", "/topics/鈣鈦礦/delete")
        self.assertEqual(s, "303 See Other")
        s, _, body = call(self.app, "GET", "/")
        self.assertNotIn("badge web'>Web 建立", body)

        # config 主題不可刪
        s, headers, _ = call(self.app, "POST", "/topics/太陽能電池/delete")
        self.assertIn("err=", headers["Location"])

    def test_create_requires_fields(self):
        s, headers, _ = call(self.app, "POST", "/topics",
                             data={"name": "", "keywords": ""})
        self.assertIn("err=", headers["Location"])

    def test_created_topic_can_run(self):
        call(self.app, "POST", "/topics",
             data={"name": "量測", "keywords": "量測, module",
                   "sources": "localjson"})
        self.run_topic("量測")
        status = self.app.run_manager.status()["量測"]
        self.assertEqual(status["state"], "done", status.get("error"))
        s, _, body = call(self.app, "GET", "/topics/量測")
        self.assertEqual(s, "200 OK")


class TestEscaping(WebTestBase):
    def test_query_reflected_safely(self):
        self.run_topic()
        s, _, body = call(self.app, "GET", "/topics/太陽能電池/patents",
                          query="q=" + quote("<script>alert(1)</script>"))
        self.assertEqual(s, "200 OK")
        self.assertNotIn("<script>alert(1)</script>", body)


if __name__ == "__main__":
    unittest.main()
