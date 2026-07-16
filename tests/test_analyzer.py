import unittest

from patentsearch.analysis.analyzer import (analyze_topic, applicant_ipc_matrix,
                                            emerging_tech, ipc_distribution,
                                            top_applicants, trend_by_year,
                                            year_ipc_hotspot)
from patentsearch.models import Patent


def make(doc_id, year, applicants, ipc, title="太陽能電池模組"):
    return Patent(source="t", doc_id=doc_id, title=title,
                  applicants=applicants, ipc=ipc,
                  app_date=f"{year}-06-01", pub_date=f"{year + 1}-01-01")


SAMPLE = [
    make("P1", 2020, ["甲公司"], ["H01L 31/042"]),
    make("P2", 2020, ["甲公司"], ["H01L 31/042", "H02S 40/34"]),
    make("P3", 2021, ["乙公司"], ["H01L 31/042"]),
    make("P4", 2022, ["甲公司", "乙公司"], ["H10K 30/50"]),
    make("P5", 2023, ["丙公司"], ["H10K 30/50"]),
    make("P6", 2023, ["丙公司"], ["H10K 30/50"]),
    make("P7", 2024, ["丙公司"], ["H10K 30/50", "H01L 31/042"]),
]


class TestBasics(unittest.TestCase):
    def test_trend_fills_gaps(self):
        trend = trend_by_year(SAMPLE, "app")
        self.assertEqual(trend[2020], 2)
        self.assertEqual(trend[2021], 1)
        self.assertEqual(list(trend), [2020, 2021, 2022, 2023, 2024])

    def test_top_applicants_dedup_per_patent(self):
        apps = dict(top_applicants(SAMPLE))
        self.assertEqual(apps["甲公司"], 3)
        self.assertEqual(apps["乙公司"], 2)   # P3 + P4（共同申請各計一次）
        self.assertEqual(apps["丙公司"], 3)

    def test_ipc_distribution_subclass(self):
        dist = dict(ipc_distribution(SAMPLE, "subclass"))
        self.assertEqual(dist["H01L"], 4)
        self.assertEqual(dist["H10K"], 4)
        self.assertEqual(dist["H02S"], 1)


class TestLayoutAndHotspot(unittest.TestCase):
    def test_matrix_counts(self):
        apps, ipcs, matrix = applicant_ipc_matrix(SAMPLE, 5, 5)
        self.assertIn("甲公司", apps)
        self.assertIn("H01L", ipcs)
        i, j = apps.index("甲公司"), ipcs.index("H01L")
        self.assertEqual(matrix[i][j], 2)   # P1、P2
        j2 = ipcs.index("H10K")
        self.assertEqual(matrix[i][j2], 1)  # P4

    def test_hotspot_shape(self):
        years, ipcs, matrix = year_ipc_hotspot(SAMPLE, 5)
        self.assertEqual(years, [2020, 2021, 2022, 2023, 2024])
        self.assertEqual(len(matrix), len(years))
        self.assertEqual(len(matrix[0]), len(ipcs))
        j = ipcs.index("H10K")
        self.assertEqual(matrix[years.index(2023)][j], 2)


class TestEmerging(unittest.TestCase):
    def test_growth_detected(self):
        rows = emerging_tech(SAMPLE, recent_years=3, min_recent=2)
        codes = [r[0] for r in rows]
        self.assertIn("H10K", codes)
        h10k = next(r for r in rows if r[0] == "H10K")
        # 近 3 年（2022–2024）4 件 vs 前 3 年（2019–2021）0 件
        self.assertEqual(h10k[1], 4)
        self.assertEqual(h10k[2], 0)
        self.assertGreater(h10k[3], 0)


class TestAnalyzeTopic(unittest.TestCase):
    def test_full_analysis(self):
        a = analyze_topic("測試主題", SAMPLE, new_patents=SAMPLE[:2],
                          search_keywords=["太陽能電池"])
        self.assertEqual(a.total, 7)
        self.assertEqual(a.year_range, (2020, 2024))
        self.assertEqual(len(a.new_patents), 2)
        self.assertTrue(a.applicants)
        self.assertTrue(a.layout_matrix[2])

    def test_empty_input(self):
        a = analyze_topic("空主題", [])
        self.assertEqual(a.total, 0)
        self.assertEqual(a.year_range, (None, None))
        self.assertEqual(a.trend_app, {})


if __name__ == "__main__":
    unittest.main()
