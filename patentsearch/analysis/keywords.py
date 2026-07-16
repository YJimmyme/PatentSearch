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
    "reducing", "reduced", "reduces", "increasing", "increases",
    "increased", "improved", "improves", "improving", "thereby",
    "further", "suitable", "configured", "formed", "having",
    "layer", "layers", "member", "members", "portion", "portions",
    "surface", "surfaces", "material", "materials",
    "while", "during", "between", "without", "within", "above",
    "below", "upon", "via", "per", "both", "either", "any", "all",
}

# 中文停用詞：專利文件常見的功能詞與樣板詞
_ZH_STOPWORDS = {
    "本發明", "本創作", "本案", "一種", "包含", "包括", "其中", "所述",
    "上述", "該", "至少", "藉由", "藉此", "用於", "具有", "提供",
    "方法", "裝置", "系統", "結構", "及其", "以及", "或其", "之一",
    "可以", "能夠", "進行", "利用", "形成", "設置", "配置", "複數",
}

# 中文功能字：n-gram 若含這些字幾乎必為跨詞雜訊（如「並降低製」），直接剔除
_ZH_FUNC_CHARS = set("的之且並與及或於係為者所將已其此該即若則亦藉俾乃每仍又")

_ZH_CHAR = r"一-鿿"
_ZH_RUN_RE = re.compile(f"[{_ZH_CHAR}]+")
_EN_TOKEN_RE = re.compile(r"[A-Za-z][A-Za-z0-9\-]{2,}")


def english_tokens(text: str) -> List[str]:
    tokens = [t.lower() for t in _EN_TOKEN_RE.findall(text or "")]
    return [t for t in tokens if t not in _EN_STOPWORDS and len(t) >= 3]


def chinese_ngrams(text: str, n_min: int = 2, n_max: int = 6) -> List[str]:
    grams: List[str] = []
    for run in _ZH_RUN_RE.findall(text or ""):
        for n in range(n_min, n_max + 1):
            for i in range(len(run) - n + 1):
                g = run[i:i + n]
                if g in _ZH_STOPWORDS:
                    continue
                if any(ch in _ZH_FUNC_CHARS for ch in g):
                    continue
                grams.append(g)
    return grams


def _is_cjk_term(s: str) -> bool:
    return bool(s) and all("一" <= ch <= "鿿" for ch in s)


def _same_phrase(term: str, kept: str) -> bool:
    """兩個中文 n-gram 是否為同一片語的錯位視窗。

    例：「由改良電極結」與「改良電極結構」共享 4 字視窗「改良電極」，
    視為同一片語，只保留一個。
    """
    if term in kept:
        return True
    if len(term) >= 4 and _is_cjk_term(term) and _is_cjk_term(kept):
        return any(term[i:i + 4] in kept for i in range(len(term) - 3))
    return False


def _collapse_substrings(counts: Counter, top_n: int) -> List[Tuple[str, int]]:
    """長詞優先：把被長詞涵蓋（或錯位重疊）的短詞去掉。

    例：「太陽能電池」與「太陽能」次數相同時，只保留「太陽能電池」。
    """
    candidates = counts.most_common(top_n * 6)
    kept: List[Tuple[str, int]] = []
    for term, cnt in sorted(candidates, key=lambda x: (-len(x[0]), -x[1])):
        covered = any(
            _same_phrase(term, longer) and cnt <= l_cnt * 1.2
            for longer, l_cnt in kept
        )
        if not covered:
            kept.append((term, cnt))
    kept.sort(key=lambda x: -x[1])
    return kept[:top_n]


def doc_term_set(text: str) -> set:
    """單篇文件的詞集合（中文 n-gram ∪ 英文詞），供文件頻率統計用。"""
    return set(chinese_ngrams(text)) | set(english_tokens(text))


def _is_excluded(term: str, excl_lowered: set) -> bool:
    """排除詞比對：完全相同、或互為子字串都算排除。

    例：排除「solar cell」時，「cell」「solar」也一併排除；
    排除「太陽能電池」時，「電池」「太陽能電池模組」也排除。
    """
    t = term.lower()
    return any(t == e or t in e or e in t for e in excl_lowered)


def discriminative_terms(
    doc_sets: List[set], global_df: Counter, global_n: int,
    top_n: int = 12, exclude: Iterable[str] = (),
    max_global_share: float = 0.35, min_count: int = 2,
) -> List[Tuple[str, int]]:
    """找出「這群文件特有」的鑑別詞。

    - doc_sets：節點內每篇文件的詞集合（:func:`doc_term_set`）
    - global_df / global_n：整個主題的詞文件頻率與文件總數
    - max_global_share：全庫出現比例超過此值的詞視為樣板詞，剔除
      （例如每篇摘要都寫「轉換效率」，對限縮沒有幫助）
    """
    excl = {e.lower() for e in exclude}
    counts: Counter = Counter()
    for s in doc_sets:
        counts.update(s)
    filtered: Counter = Counter()
    for term, cnt in counts.items():
        if cnt < min_count or _is_excluded(term, excl):
            continue
        if global_df.get(term, cnt) / max(global_n, 1) > max_global_share:
            continue
        filtered[term] = cnt
    return _collapse_substrings(filtered, top_n)


def top_keywords(texts: Iterable[str], top_n: int = 30,
                 exclude: Iterable[str] = (),
                 max_share: float = 0.45) -> List[Tuple[str, int]]:
    """統計一批文字中的熱門關鍵詞（中英文混合）。

    ``exclude``：要排除的詞（通常放檢索關鍵字本身，避免洗版）。
    ``max_share``：文件數 ≥ 20 時，出現在超過此比例文件中的詞
    視為背景詞彙（樣板句、領域通用語）不列入——「熱門」關鍵詞
    應該是集中於部分案件的特徵詞，而不是每篇都有的詞。
    """
    texts = list(texts)
    excl = {e.lower() for e in exclude}
    zh_counts: Counter = Counter()
    en_counts: Counter = Counter()
    for text in texts:
        zh_counts.update(set(chinese_ngrams(text)))   # 每篇文件計一次
        en_counts.update(set(english_tokens(text)))
    if len(texts) >= 20:
        cap = len(texts) * max_share
        zh_counts = Counter({t: c for t, c in zh_counts.items() if c <= cap})
        en_counts = Counter({t: c for t, c in en_counts.items() if c <= cap})

    zh_top = _collapse_substrings(
        Counter({t: c for t, c in zh_counts.items()
                 if c >= 2 and not _is_excluded(t, excl)}),
        top_n,
    )
    en_top = [
        (t, c) for t, c in en_counts.most_common(top_n)
        if c >= 2 and not _is_excluded(t, excl)
    ]
    merged = sorted(zh_top + en_top, key=lambda x: -x[1])
    return merged[:top_n]
