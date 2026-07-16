import unittest

from patentsearch.models import (Patent, ipc_level, normalize_date,
                                 normalize_ipc, split_multi)


class TestNormalizeDate(unittest.TestCase):
    def test_formats(self):
        self.assertEqual(normalize_date("20230105"), "2023-01-05")
        self.assertEqual(normalize_date("2023/01/05"), "2023-01-05")
        self.assertEqual(normalize_date("2023-01-05"), "2023-01-05")
        self.assertEqual(normalize_date("2023.01.05"), "2023-01-05")
        self.assertEqual(normalize_date("202301"), "2023-01-01")
        self.assertEqual(normalize_date("2023"), "2023-01-01")

    def test_roc_year(self):
        # 民國 112 年 = 西元 2023
        self.assertEqual(normalize_date("1120105"), "2023-01-05")

    def test_invalid(self):
        self.assertEqual(normalize_date(None), "")
        self.assertEqual(normalize_date(""), "")
        self.assertEqual(normalize_date("abc"), "")
        self.assertEqual(normalize_date("20231345"), "")


class TestIpc(unittest.TestCase):
    def test_normalize(self):
        self.assertEqual(normalize_ipc("h01l  31/042"), "H01L 31/042")
        self.assertEqual(normalize_ipc("H01L31/042"), "H01L 31/042")
        self.assertEqual(normalize_ipc("H02S 40/34"), "H02S 40/34")

    def test_levels(self):
        code = "H01L 31/042"
        self.assertEqual(ipc_level(code, "section"), "H")
        self.assertEqual(ipc_level(code, "class"), "H01")
        self.assertEqual(ipc_level(code, "subclass"), "H01L")
        self.assertEqual(ipc_level(code, "group"), "H01L 31")


class TestSplitMulti(unittest.TestCase):
    def test_separators(self):
        self.assertEqual(split_multi("甲公司;乙公司"), ["甲公司", "乙公司"])
        self.assertEqual(split_multi("甲；乙|丙"), ["甲", "乙", "丙"])
        self.assertEqual(split_multi(["A", "B;C"]), ["A", "B", "C"])
        self.assertEqual(split_multi(None), [])


class TestPatent(unittest.TestCase):
    def test_years(self):
        p = Patent(source="t", doc_id="X1", app_date="2021-03-01",
                   pub_date="2022-09-01")
        self.assertEqual(p.app_year, 2021)
        self.assertEqual(p.pub_year, 2022)
        self.assertEqual(p.best_year(), 2021)
        p2 = Patent(source="t", doc_id="X2", pub_date="2022-09-01")
        self.assertEqual(p2.best_year(), 2022)


if __name__ == "__main__":
    unittest.main()
