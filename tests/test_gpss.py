import unittest

from patentsearch.sources.base import SourceError
from patentsearch.sources.gpss import (GpssSource, _as_text, _extract_records)

# 模擬 GPSS JSON 回應（欄位代碼依開放API慣例；實際格式以 TIPO 文件為準）
FIXTURE = {
    "gpss-API": {
        "status": "success",
        "total-record-count": "2",
        "patents": {
            "patent": [
                {
                    "PN": "TW202412345",
                    "AN": "112123456",
                    "TI": "太陽能電池模組結構",
                    "AB": "本創作揭示一種太陽能電池模組…",
                    "PA": "甲公司;乙公司",
                    "IN": "林志明；陳雅婷",
                    "IC": "H01L 31/042;H02S 40/34",
                    "AD": "20230105",
                    "PD": "20240301",
                },
                {
                    "PN": "TW202498765",
                    "TI": {"#text": "鈣鈦礦太陽能電池"},
                    "PA": "丙公司",
                    "IC": "H10K 30/50",
                    "AD": "1120720",  # 民國年
                },
            ]
        },
    }
}


class TestExtractRecords(unittest.TestCase):
    def test_finds_list(self):
        records = _extract_records(FIXTURE)
        self.assertEqual(len(records), 2)
        self.assertEqual(records[0]["PN"], "TW202412345")

    def test_single_record_dict(self):
        single = {"gpss-API": {"patents": {"patent": {"PN": "TW1", "TI": "x"}}}}
        records = _extract_records(single)
        self.assertEqual(len(records), 1)

    def test_no_records(self):
        self.assertIsNone(_extract_records({"gpss-API": {"status": "error"}}))


class TestToPatent(unittest.TestCase):
    def setUp(self):
        self.src = GpssSource({"user_code": "TEST"})

    def test_full_record(self):
        records = _extract_records(FIXTURE)
        p = self.src._to_patent(records[0])
        self.assertEqual(p.doc_id, "TW202412345")
        self.assertEqual(p.title, "太陽能電池模組結構")
        self.assertEqual(p.applicants, ["甲公司", "乙公司"])
        self.assertEqual(p.inventors, ["林志明", "陳雅婷"])
        self.assertEqual(p.ipc, ["H01L 31/042", "H02S 40/34"])
        self.assertEqual(p.app_date, "2023-01-05")
        self.assertEqual(p.pub_date, "2024-03-01")
        self.assertEqual(p.country, "TW")

    def test_nested_text_and_roc_date(self):
        records = _extract_records(FIXTURE)
        p = self.src._to_patent(records[1])
        self.assertEqual(p.title, "鈣鈦礦太陽能電池")
        self.assertEqual(p.app_date, "2023-07-20")

    def test_as_text_variants(self):
        self.assertEqual(_as_text("abc "), "abc")
        self.assertEqual(_as_text({"#text": "xyz"}), "xyz")
        self.assertEqual(_as_text(["a", "b"]), "a; b")
        self.assertEqual(_as_text(None), "")


class TestParamsAndValidation(unittest.TestCase):
    def test_build_params(self):
        src = GpssSource({"user_code": "CODE", "databases": "TWA,TWB",
                          "query_field": "TI", "max_results": 100})
        params = src._build_params("CODE", ["太陽能電池", "solar cell"])
        self.assertEqual(params["userCode"], "CODE")
        self.assertEqual(params["patDB"], "TWA,TWB")
        self.assertEqual(params["expQty"], 100)
        self.assertEqual(params["TI"], '太陽能電池 or "solar cell"')

    def test_missing_user_code(self):
        src = GpssSource({"user_code": ""})
        with self.assertRaises(SourceError):
            src.search(["太陽能"])


if __name__ == "__main__":
    unittest.main()
