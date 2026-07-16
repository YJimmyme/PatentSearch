import os
import tempfile
import unittest

from patentsearch.models import Patent
from patentsearch.storage import Store


def make(doc_id, title="測試專利", abstract=""):
    return Patent(source="t", doc_id=doc_id, title=title, abstract=abstract,
                  applicants=["甲公司"], ipc=["H01L 31/042"],
                  app_date="2023-01-01")


class TestStore(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = Store(os.path.join(self.tmp.name, "test.db"))

    def tearDown(self):
        self.store.close()
        self.tmp.cleanup()

    def test_dedupe(self):
        new1 = self.store.upsert_patents("主題A", [make("P1"), make("P2")])
        self.assertEqual(len(new1), 2)
        new2 = self.store.upsert_patents("主題A", [make("P2"), make("P3")])
        self.assertEqual([p.doc_id for p in new2], ["P3"])
        self.assertEqual(len(self.store.patents_for_topic("主題A")), 3)

    def test_same_docid_different_topic(self):
        self.store.upsert_patents("主題A", [make("P1")])
        new = self.store.upsert_patents("主題B", [make("P1")])
        self.assertEqual(len(new), 1)   # 不同主題各自獨立

    def test_backfill_missing_fields(self):
        self.store.upsert_patents("主題A", [make("P1", abstract="")])
        self.store.upsert_patents("主題A", [make("P1", abstract="補上的摘要")])
        p = self.store.patents_for_topic("主題A")[0]
        self.assertEqual(p.abstract, "補上的摘要")

    def test_roundtrip_fields(self):
        src = Patent(source="t", doc_id="X1", title="標題", abstract="摘要",
                     applicants=["甲", "乙"], inventors=["丙"],
                     ipc=["H01L 31/042", "H02S 40/34"],
                     app_date="2022-02-02", pub_date="2023-03-03",
                     country="TW", kind="A", url="https://example.com",
                     raw={"k": "v"})
        self.store.upsert_patents("主題A", [src])
        p = self.store.patents_for_topic("主題A")[0]
        self.assertEqual(p.applicants, ["甲", "乙"])
        self.assertEqual(p.ipc, ["H01L 31/042", "H02S 40/34"])
        self.assertEqual(p.raw, {"k": "v"})

    def test_runs_and_stats(self):
        self.store.upsert_patents("主題A", [make("P1")])
        self.store.record_run("主題A", "t", "kw", 1, 1)
        self.assertIsNotNone(self.store.last_run_time("主題A"))
        stats = self.store.topic_stats()
        self.assertEqual(stats[0]["topic"], "主題A")
        self.assertEqual(stats[0]["total"], 1)
        self.assertEqual(len(self.store.recent_runs()), 1)

    def test_skip_empty_doc_id(self):
        new = self.store.upsert_patents("主題A", [make("")])
        self.assertEqual(new, [])


if __name__ == "__main__":
    unittest.main()
