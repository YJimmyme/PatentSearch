import csv
import os
import tempfile
import unittest

from patentsearch.analysis import analyze_topic
from patentsearch.models import Patent
from patentsearch.report import export_csv, render_report, write_report
from patentsearch.report.charts import hbar_chart, heatmap, line_chart


def make(doc_id, year, applicants, ipc, title):
    return Patent(source="t", doc_id=doc_id, title=title,
                  applicants=applicants, ipc=ipc, country="TW",
                  app_date=f"{year}-06-01", pub_date=f"{year + 1}-01-01")


SAMPLE = [
    make("P1", 2021, ["甲公司"], ["H01L 31/042"], "太陽能電池模組"),
    make("P2", 2022, ["乙公司"], ["H10K 30/50"], "鈣鈦礦太陽能電池"),
    make("P3", 2023, ["甲公司"], ["H10K 30/50"], "<script>alert(1)</script>"),
]


class TestCharts(unittest.TestCase):
    def test_hbar(self):
        svg = hbar_chart([("甲公司", 10), ("乙公司", 3)])
        self.assertIn("<svg", svg)
        self.assertIn("甲公司", svg)

    def test_hbar_empty(self):
        self.assertIn("無資料", hbar_chart([]))

    def test_line(self):
        svg = line_chart([2021, 2022], {"申請": [1, 5]})
        self.assertIn("polyline", svg)

    def test_heatmap(self):
        svg = heatmap(["甲"], ["H01L", "H10K"], [[2, 0]])
        self.assertIn("rect", svg)
        self.assertIn("H10K", svg)


class TestReport(unittest.TestCase):
    def test_render_sections_and_escaping(self):
        a = analyze_topic("太陽能電池", SAMPLE, new_patents=SAMPLE[:1])
        html = render_report(a, sources=["localjson"])
        for section in ["年度申請／公開趨勢", "主要申請人", "IPC 技術分類分布",
                        "專利佈局矩陣", "技術熱點", "新興技術", "熱門關鍵詞",
                        "各國佈局", "本次新增專利", "專利明細"]:
            self.assertIn(section, html)
        self.assertIn("累計專利件數", html)
        # XSS 防護：惡意標題必須被跳脫
        self.assertNotIn("<script>alert(1)</script>", html)
        self.assertIn("&lt;script&gt;", html)

    def test_write_report_and_csv(self):
        a = analyze_topic("測試/主題 X", SAMPLE)
        with tempfile.TemporaryDirectory() as tmp:
            path = write_report(a, tmp)
            self.assertTrue(os.path.exists(path))
            self.assertTrue(path.endswith(".html"))
            latest = [f for f in os.listdir(tmp) if f.startswith("latest_")]
            self.assertEqual(len(latest), 1)

            csv_path = os.path.join(tmp, "out.csv")
            export_csv(SAMPLE, csv_path)
            with open(csv_path, encoding="utf-8-sig") as f:
                rows = list(csv.reader(f))
            self.assertEqual(len(rows), 4)   # 表頭 + 3 筆
            self.assertEqual(rows[1][0], "P1")

    def test_empty_analysis_renders(self):
        a = analyze_topic("空主題", [])
        html = render_report(a)
        self.assertIn("空主題", html)


if __name__ == "__main__":
    unittest.main()
