import unittest

from patentsearch.analysis.tree import (build_tree, format_tree_text,
                                        rank_key_patents)
from patentsearch.models import Patent
from patentsearch.report.tree_report import render_tree_html


def make(doc_id, year, ipc, title, abstract="", kind="A", applicants=None):
    return Patent(source="t", doc_id=doc_id, title=title, abstract=abstract,
                  kind=kind, applicants=applicants or ["甲公司"], ipc=ipc,
                  app_date=f"{year}-06-01")


SAMPLE = (
    # H01L 群：矽晶（多件，含鈍化層關鍵詞群）
    [make(f"S{i}", 2019 + i % 5, ["H01L 31/042"], f"矽晶太陽能電池鈍化層結構{i}",
          "本發明關於鈍化層與抗反射鍍膜。") for i in range(6)]
    + [make(f"T{i}", 2020 + i % 4, ["H01L 31/18"], f"太陽能電池製造方法{i}",
            "低溫製程與雷射開孔。") for i in range(5)]
    # H10K 群：鈣鈦礦
    + [make(f"P{i}", 2021 + i % 4, ["H10K 30/50"], f"鈣鈦礦太陽能電池{i}",
            "鈣鈦礦光吸收層。", kind="B" if i % 2 else "A",
            applicants=["乙公司"]) for i in range(6)]
    # G 部門：量測（少量 → 應被保留或併入其他）
    + [make(f"G{i}", 2022, ["G01R 31/26"], f"太陽能電池量測裝置{i}")
       for i in range(2)]
    # 無 IPC → 未分類
    + [make("N1", 2023, [], "無分類的太陽能技術")]
)


class TestBuildTree(unittest.TestCase):
    def setUp(self):
        self.root = build_tree(SAMPLE, search_keywords=["太陽能"],
                               leaf_size=3, min_count=2)

    def test_root(self):
        self.assertEqual(self.root.count, len(SAMPLE))
        self.assertEqual(self.root.depth, 0)
        self.assertTrue(self.root.children)

    def test_children_are_narrower_and_disjoint(self):
        total = sum(c.count for c in self.root.children)
        self.assertEqual(total, self.root.count)   # 互斥且涵蓋全部
        for c in self.root.children:
            self.assertLess(c.count, self.root.count)
            self.assertGreaterEqual(c.share, 0)

    def test_section_labels(self):
        labels = [c.label for c in self.root.children]
        self.assertIn("H 電學", labels)
        self.assertIn("未分類", labels)

    def test_deeper_levels_narrow(self):
        h = next(c for c in self.root.children if c.label == "H 電學")
        self.assertTrue(h.children)
        for child in h.children:
            self.assertLessEqual(child.count, h.count)
            self.assertGreater(child.depth, h.depth)

    def test_key_patents_ranked(self):
        for node in [self.root] + self.root.children:
            scores = [s for _, s in node.key_patents]
            self.assertEqual(scores, sorted(scores, reverse=True))

    def test_path_accumulates(self):
        h = next(c for c in self.root.children if c.label == "H 電學")
        self.assertEqual(h.path, ["H 電學"])
        if h.children:
            deeper = h.children[0]
            self.assertEqual(deeper.path[0], "H 電學")
            self.assertEqual(len(deeper.path), 2)


class TestRanking(unittest.TestCase):
    def test_scoring_prefers_title_hits_and_granted(self):
        a = make("A1", 2022, ["H01L 31/042"], "鈣鈦礦太陽能電池", kind="B")
        b = make("B1", 2022, ["H01L 31/042"], "某種裝置", kind="A")
        ranked = rank_key_patents([a, b], search_keywords=["鈣鈦礦"])
        self.assertEqual(ranked[0][0].doc_id, "A1")
        self.assertGreater(ranked[0][1], ranked[1][1])


class TestOutputs(unittest.TestCase):
    def test_ascii_tree(self):
        root = build_tree(SAMPLE, leaf_size=3)
        text = format_tree_text(root)
        self.assertIn("全部專利", text)
        self.assertIn("H 電學", text)
        self.assertIn("★", text)   # 葉節點的代表專利

    def test_html_tree(self):
        root = build_tree(SAMPLE, search_keywords=["太陽能"], leaf_size=3)
        html = render_tree_html("太陽能電池", root)
        self.assertIn("<details", html)
        self.assertIn("技術樹：太陽能電池", html)
        self.assertIn("H 電學", html)
        self.assertIn("代表專利", html)

    def test_html_escapes(self):
        evil = [make("X1", 2022, ["H01L 31/042"],
                     "<script>alert(1)</script>")] * 3
        root = build_tree(evil, leaf_size=1)
        html = render_tree_html("t", root)
        self.assertNotIn("<script>alert(1)</script>", html)

    def test_empty(self):
        root = build_tree([])
        self.assertEqual(root.count, 0)
        self.assertTrue(root.is_leaf())
        self.assertIn("全部專利", format_tree_text(root))


if __name__ == "__main__":
    unittest.main()
