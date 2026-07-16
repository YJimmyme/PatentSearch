"""標題／摘要關鍵詞統計（支援中英文，不需外部斷詞套件）。

作法：
- 英文：以非字母數字切詞、轉小寫、過濾停用詞與過短字。
- 中文：抽出連續漢字片段後取 2～4 字的 n-gram，
  以「較長詞優先、去除被較長詞涵蓋的短詞」的方式收斂結果。
這不是完整的斷詞，但對「熱門技術用語」統計已相當實用。
"""

from __future__ import annotations

import re
from collections import Counter
from typing import Iterable, List, Tuple

_EN_STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "are", "has",
    "have", "can", "one", "two", "such", "which", "wherein", "thereof",
    "into", "onto", "when", "where", "each", "least", "than", "then",
    "also", "may", "was", "were", "been", "being", "its", "said",
    "method", "methods", "system", "systems", "device", "devices",
    "apparatus", "thereon", "therein", "comprising", "comprises",
    "includes", "including", "based", "using", "use", "used", "provided",
    "present", "invention", "disclosure", "disclosed", "embodiment",
    "embodiments", "first", "second", "third", "plurality", "according",
    "more", "other", "same", "unit", "units", "part", "parts",
}

# 中文停用詞：專利文件常見的功能詞與樣板詞
_ZH_STOPWORDS = {
    "本發明", "本創作", "本案", "一種", "包含", "包括", "其中", "所述",
    "上述", "該", "至少", "藉由", "藉此", "用於", "具有", "提供",
    "方法", "裝置", "系統", "結構", "及其", "以及", "或其", "之一",
    "可以", "能夠", "進行", "利用", "形成", "設置", "配置", "複數",
}

_ZH_CHAR = r"一-鿿"
_ZH_RUN_RE = re.compile(f"[{_ZH_CHAR}]+")
_EN_TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9\-]{2,}")


def english_tokens(text: str) -> List[str]:
    tokens = [t.lower() for t in _EN_TOKEN_RE.findall(text or "")]
    return [t for t in tokens if t not in _EN_STOPWORDS and len(t) >= 3]


def chinese_ngrams(text: str, n_min: int = 2, n_max: int = 4) -> List[str]:
    grams: List[str] = []
    for run in _ZH_RUN_RE.findall(text or ""):
        for n in range(n_min, n_max + 1):
            for i in range(len(run) - n + 1):
                g = run[i:i + n]
                if g not in _ZH_STOPWORDS:
                    grams.append(g)
    return grams


def _collapse_substrings(counts: Counter, top_n: int) -> List[Tuple[str, int]]:
    """長詞優先：若短詞幾乎只出現在某個長詞裡，就把短詞去掉。

    例：「太陽能電池」與「太陽能」次數相同時，只保留「太陽能電池」。
    """
    candidates = counts.most_common(top_n * 6)
    kept: List[Tuple[str, int]] = []
    for term, cnt in sorted(candidates, key=lambda x: (-len(x[0]), -x[1])):
        covered = any(
            term in longer and cnt <= l_cnt * 1.2
            for longer, l_cnt in kept
        )
        if not covered:
            kept.append((term, cnt))
    kept.sort(key=lambda x: -x[1])
    return kept[:top_n]


def top_keywords(texts: Iterable[str], top_n: int = 30,
                 exclude: Iterable[str] = ()) -> List[Tuple[str, int]]:
    """統計一批文字中的熱門關鍵詞（中英文混合）。

    ``exclude``：要排除的詞（通常放檢索關鍵字本身，避免洗版）。
    """
    excl = {e.lower() for e in exclude}
    zh_counts: Counter = Counter()
    en_counts: Counter = Counter()
    for text in texts:
        zh_counts.update(set(chinese_ngrams(text)))   # 每篇文件計一次
        en_counts.update(set(english_tokens(text)))

    zh_top = _collapse_substrings(
        Counter({t: c for t, c in zh_counts.items()
                 if c >= 2 and t.lower() not in excl}),
        top_n,
    )
    en_top = [
        (t, c) for t, c in en_counts.most_common(top_n)
        if c >= 2 and t not in excl
    ]
    merged = sorted(zh_top + en_top, key=lambda x: -x[1])
    return merged[:top_n]
