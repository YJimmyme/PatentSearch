"""技術樹（drill-down tree）：決策樹式的逐層限縮索引。

從主題的全部專利出發，依序以下列維度往下展開：

    IPC 大類（section）→ IPC 類（class）→ IPC 次類（subclass）
    → IPC 主目（main group）→ 關鍵詞

每往下一層，節點涵蓋的專利就更限縮；每個節點內再以透明的
重要度評分排出「代表性關鍵專利」，讓使用者像走決策樹一樣，
一路點到最關鍵、最聚焦的少數案件。

分群原則：
- IPC 各層以「第一個 IPC（主分類）」歸類，確保子節點互斥、
  越往下真正越限縮；無 IPC 的案件歸入「未分類」。
- 關鍵詞層以節點內高頻詞分群，每件專利只歸入排名最前的命中詞。
- 只有一個子節點的層級會自動略過（避免無意義的一直線）。
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from patentsearch.analysis.keywords import (discriminative_terms,
                                            doc_term_set, top_keywords)
from patentsearch.models import IPC_SECTION_NAMES, Patent, ipc_level

# (維度代碼, 顯示名稱)
LEVELS: List[Tuple[str, str]] = [
    ("ipc_section", "IPC 大類"),
    ("ipc_class", "IPC 類"),
    ("ipc_subclass", "IPC 次類"),
    ("ipc_group", "IPC 主目"),
    ("keyword", "關鍵詞"),
]

_OTHER = "其他"
_UNCLASSIFIED = "未分類"


@dataclass
class TreeNode:
    """技術樹節點：一個「限縮條件」與其涵蓋的專利子集。"""

    label: str                    # 條件值，例如 "H01L" 或 "鈣鈦礦"
    dimension: str                # 條件維度顯示名稱，例如 "IPC 次類"
    count: int
    share: float                  # 佔父節點的比例 0..1
    depth: int
    path: List[str]               # 從根到此節點的條件序列
    keywords: List[Tuple[str, int]] = field(default_factory=list)
    top_applicants: List[Tuple[str, int]] = field(default_factory=list)
    key_patents: List[Tuple[Patent, float]] = field(default_factory=list)
    children: List["TreeNode"] = field(default_factory=list)
    patents: List[Patent] = field(default_factory=list)

    def is_leaf(self) -> bool:
        return not self.children


def build_tree(
    patents: Sequence[Patent],
    search_keywords: Sequence[str] = (),
    max_depth: int = 5,
    min_count: int = 2,
    leaf_size: int = 8,
    top_children: int = 8,
    key_patents_per_node: int = 5,
) -> TreeNode:
    """建立技術樹。

    - max_depth：最多展開幾層（依 LEVELS 順序）
    - min_count：子節點至少要有幾件專利，否則併入「其他」
    - leaf_size：節點件數小於等於此值就不再往下分
    - top_children：每層最多保留幾個子節點（其餘併入「其他」）
    """
    patents = list(patents)
    # 全主題的詞文件頻率：關鍵詞層用來剔除「每篇都在講」的樣板詞
    corpus = _Corpus(patents)
    root = _make_node("全部專利", "主題", patents, len(patents) or 1, 0, [],
                      search_keywords, key_patents_per_node, corpus)
    _expand(root, level_idx=0, search_keywords=list(search_keywords),
            max_depth=max_depth, min_count=min_count, leaf_size=leaf_size,
            top_children=top_children, key_n=key_patents_per_node,
            corpus=corpus)
    return root


class _Corpus:
    """整個主題的詞統計快取（每件專利的詞集合 + 全庫文件頻率）。"""

    def __init__(self, patents: Sequence[Patent]):
        self.doc_sets: Dict[int, set] = {
            id(p): doc_term_set(f"{p.title}\n{p.abstract}") for p in patents
        }
        self.global_df: Counter = Counter()
        for s in self.doc_sets.values():
            self.global_df.update(s)
        self.total = len(patents)

    def sets_for(self, patents: Sequence[Patent]) -> List[set]:
        return [self.doc_sets.get(id(p)) or
                doc_term_set(f"{p.title}\n{p.abstract}") for p in patents]


# ---------------------------------------------------------------- 展開

def _expand(node: TreeNode, level_idx: int, search_keywords: List[str],
            max_depth: int, min_count: int, leaf_size: int,
            top_children: int, key_n: int, corpus: "_Corpus") -> None:
    if node.depth >= max_depth or node.count <= leaf_size:
        return
    while level_idx < len(LEVELS):
        dim_code, dim_name = LEVELS[level_idx]
        groups = _partition(node.patents, dim_code, search_keywords,
                            exclude_terms=node.path, corpus=corpus)
        groups = _consolidate(groups, min_count, top_children)
        level_idx += 1
        if len(groups) <= 1:
            continue  # 這一層分不出東西（例如全部同一大類）→ 跳到下一層
        for label, sub in groups:
            child = _make_node(label, dim_name, sub, node.count,
                               node.depth + 1, node.path + [label],
                               search_keywords, key_n, corpus)
            node.children.append(child)
            if label not in (_OTHER, _UNCLASSIFIED):
                _expand(child, level_idx, search_keywords, max_depth,
                        min_count, leaf_size, top_children, key_n, corpus)
        return


def _partition(patents: Sequence[Patent], dim_code: str,
               search_keywords: List[str], exclude_terms: Sequence[str],
               corpus: "_Corpus") -> Dict[str, List[Patent]]:
    """把節點內的專利依維度切成互斥子集。"""
    groups: Dict[str, List[Patent]] = defaultdict(list)
    if dim_code.startswith("ipc_"):
        level = dim_code.split("_", 1)[1]
        for p in patents:
            primary = p.ipc[0] if p.ipc else ""
            code = ipc_level(primary, level) if primary else ""
            if not code:
                groups[_UNCLASSIFIED].append(p)
            elif level == "section":
                groups[IPC_SECTION_NAMES.get(code, code)].append(p)
            else:
                groups[code].append(p)
        return groups

    if dim_code == "keyword":
        doc_sets = corpus.sets_for(patents)
        exclude = list(search_keywords) + list(exclude_terms)
        terms = [t for t, _ in discriminative_terms(
            doc_sets, corpus.global_df, corpus.total,
            top_n=12, exclude=exclude)]
        for p, terms_of_doc in zip(patents, doc_sets):
            for term in terms:   # terms 依鑑別度排序，命中最前面的就歸入
                if term in terms_of_doc:
                    groups[term].append(p)
                    break
            else:
                groups[_OTHER].append(p)
        return groups

    raise ValueError(f"未知維度：{dim_code}")


def _consolidate(groups: Dict[str, List[Patent]], min_count: int,
                 top_children: int) -> List[Tuple[str, List[Patent]]]:
    """小群併入「其他」、限制子節點數、依件數排序。"""
    named = [(k, v) for k, v in groups.items()
             if k not in (_OTHER, _UNCLASSIFIED)]
    named.sort(key=lambda kv: -len(kv[1]))
    keep = [(k, v) for k, v in named[:top_children] if len(v) >= min_count]
    dropped = [kv for kv in named if kv not in keep]

    other = groups.get(_OTHER, [])[:]
    for _, v in dropped:
        other.extend(v)
    out = keep
    if other:
        out = out + [(_OTHER, other)]
    if groups.get(_UNCLASSIFIED):
        out = out + [(_UNCLASSIFIED, groups[_UNCLASSIFIED])]
    return out


# ---------------------------------------------------------------- 節點內容

def _make_node(label: str, dimension: str, patents: List[Patent],
               parent_count: int, depth: int, path: List[str],
               search_keywords: Sequence[str], key_n: int,
               corpus: Optional["_Corpus"] = None) -> TreeNode:
    exclude = list(search_keywords) + list(path)
    if corpus is not None and depth > 0:
        # 節點關鍵詞用「鑑別詞」：只顯示這個子集特有、全庫不氾濫的詞
        kw = discriminative_terms(corpus.sets_for(patents),
                                  corpus.global_df, corpus.total,
                                  top_n=5, exclude=exclude)
    else:
        texts = [f"{p.title}\n{p.abstract}" for p in patents]
        kw = top_keywords(texts, top_n=5, exclude=exclude)
    applicants: Counter = Counter()
    for p in patents:
        for a in set(a.strip() for a in p.applicants if a.strip()):
            applicants[a] += 1
    return TreeNode(
        label=label, dimension=dimension, count=len(patents),
        share=len(patents) / max(parent_count, 1), depth=depth, path=path,
        keywords=kw, top_applicants=applicants.most_common(3),
        key_patents=rank_key_patents(patents, search_keywords, path)[:key_n],
        patents=patents,
    )


def rank_key_patents(
    patents: Sequence[Patent], search_keywords: Sequence[str] = (),
    path_terms: Sequence[str] = (),
) -> List[Tuple[Patent, float]]:
    """節點內的「關鍵專利」排序（透明的啟發式評分）。

    評分項目：
    - 關鍵詞命中：標題每命中一詞 +3、摘要每命中一詞 +1
      （比對詞 = 檢索關鍵字 + 節點路徑上的關鍵詞條件）
    - 已公告／獲證（kind 含 B）：+2
    - 新近度：依年度線性給 0~3 分（越新越高）
    - 技術廣度：IPC 分類數，最多 +3
    """
    terms = [t.lower() for t in list(search_keywords) + list(path_terms)
             if t and t not in (_OTHER, _UNCLASSIFIED)]
    years = [p.best_year() for p in patents if p.best_year()]
    y_lo, y_hi = (min(years), max(years)) if years else (0, 0)

    scored: List[Tuple[Patent, float]] = []
    for p in patents:
        title = p.title.lower()
        abstract = p.abstract.lower()
        score = 0.0
        for t in terms:
            if t in title:
                score += 3
            if t in abstract:
                score += 1
        if "B" in (p.kind or "").upper():
            score += 2
        year = p.best_year()
        if year and y_hi > y_lo:
            score += 3 * (year - y_lo) / (y_hi - y_lo)
        score += min(len(p.ipc), 3)
        scored.append((p, round(score, 2)))
    scored.sort(key=lambda x: (-x[1], x[0].doc_id))
    return scored


# ---------------------------------------------------------------- 文字輸出

def format_tree_text(node: TreeNode, max_key: int = 3,
                     _prefix: str = "", _is_last: bool = True) -> str:
    """ASCII 樹（CLI --print 用）。"""
    lines: List[str] = []
    if node.depth == 0:
        lines.append(f"{node.label}（{node.count} 件）")
    else:
        branch = "└─ " if _is_last else "├─ "
        share = f"{node.share * 100:.0f}%"
        lines.append(f"{_prefix}{branch}{node.label}"
                     f"（{node.count} 件，{share}）")
    child_prefix = _prefix + ("   " if _is_last else "│  ") \
        if node.depth > 0 else ""
    if node.is_leaf() and node.key_patents:
        for p, score in node.key_patents[:max_key]:
            lines.append(f"{child_prefix}   ★ {p.doc_id} "
                         f"{p.title[:28]}（{score:g} 分）")
    for i, child in enumerate(node.children):
        lines.append(format_tree_text(
            child, max_key, child_prefix, i == len(node.children) - 1))
    return "\n".join(lines)
