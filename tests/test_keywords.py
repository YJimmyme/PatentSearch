import unittest

from patentsearch.analysis.keywords import (chinese_ngrams, english_tokens,
                                            top_keywords)


class TestTokenizers(unittest.TestCase):
    def test_english_filters_stopwords(self):
        tokens = english_tokens(
            "A method for manufacturing perovskite solar cells")
        self.assertIn("perovskite", tokens)
        self.assertIn("solar", tokens)
        self.assertNotIn("method", tokens)      # 停用詞
        self.assertNotIn("for", tokens)

    def test_chinese_ngrams(self):
        grams = chinese_ngrams("鈣鈦礦太陽能電池")
        self.assertIn("鈣鈦礦", grams)
        self.assertIn("太陽能電", grams)


class TestTopKeywords(unittest.TestCase):
    def test_longer_term_wins(self):
        texts = ["鈣鈦礦太陽能電池結構"] * 5 + ["鈣鈦礦材料改質"] * 2
        top = dict(top_keywords(texts, top_n=10))
        self.assertIn("鈣鈦礦", top)
        # 「鈣鈦」「鈦礦」等被「鈣鈦礦」涵蓋的短詞不應出現
        self.assertNotIn("鈣鈦", top)

    def test_exclude(self):
        texts = ["solar cell efficiency improvement"] * 3
        top = dict(top_keywords(texts, top_n=10, exclude=["solar"]))
        self.assertNotIn("solar", top)
        self.assertIn("efficiency", top)

    def test_min_count(self):
        top = dict(top_keywords(["unique 唯一出現詞"], top_n=10))
        self.assertEqual(top, {})   # 出現一次的詞不列入


if __name__ == "__main__":
    unittest.main()
