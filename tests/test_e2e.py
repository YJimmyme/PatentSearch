"""端到端測試：用 localjson 來源跑完整 CLI 流程（init → run → analyze → export）。"""

import os
import tempfile
import unittest

from patentsearch.cli import main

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


class TestEndToEnd(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = os.path.join(self.tmp.name, "config.yaml")
        with open(self.cfg, "w", encoding="utf-8") as f:
            f.write(CONFIG_TPL.format(tmp=self.tmp.name, sample=SAMPLE))

    def tearDown(self):
        self.tmp.cleanup()

    def test_full_flow(self):
        # 第一次 run：全部都是新增
        rc = main(["run", "-c", self.cfg])
        self.assertEqual(rc, 0)
        reports = os.listdir(os.path.join(self.tmp.name, "reports"))
        self.assertTrue(any(f.endswith(".html") for f in reports))
        self.assertTrue(any(f.endswith(".csv") for f in reports))

        # 報告內容抽查
        html_files = sorted(f for f in reports if f.startswith("report_"))
        with open(os.path.join(self.tmp.name, "reports", html_files[0]),
                  encoding="utf-8") as f:
            html = f.read()
        self.assertIn("專利佈局矩陣", html)
        self.assertIn("技術熱點", html)

        # 第二次 run：同樣資料 → 新增 0（去重）
        rc = main(["run", "-c", self.cfg])
        self.assertEqual(rc, 0)

        # analyze / list / export 都能正常執行
        self.assertEqual(main(["analyze", "-c", self.cfg]), 0)
        self.assertEqual(main(["list", "-c", self.cfg]), 0)
        out_csv = os.path.join(self.tmp.name, "export.csv")
        self.assertEqual(
            main(["export", "-c", self.cfg, "--topic", "太陽能電池",
                  "--out", out_csv]), 0)
        self.assertTrue(os.path.exists(out_csv))

    def test_search_command(self):
        rc = main(["search", "-c", self.cfg, "-q", "鈣鈦礦",
                   "-s", "localjson", "--save-topic", "鈣鈦礦"])
        self.assertEqual(rc, 0)
        rc = main(["export", "-c", self.cfg, "--topic", "鈣鈦礦",
                   "--out", os.path.join(self.tmp.name, "p.csv")])
        self.assertEqual(rc, 0)

    def test_init_creates_template(self):
        cfg2 = os.path.join(self.tmp.name, "new_config.yaml")
        self.assertEqual(main(["init", "-c", cfg2]), 0)
        self.assertTrue(os.path.exists(cfg2))
        # 已存在時不覆寫
        self.assertEqual(main(["init", "-c", cfg2]), 1)
        self.assertEqual(main(["init", "-c", cfg2, "--force"]), 0)


if __name__ == "__main__":
    unittest.main()
