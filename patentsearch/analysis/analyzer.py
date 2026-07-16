"""IPTECH 式專利分析：趨勢、佈局、熱點、新興技術。

所有函式的輸入都是標準化的 :class:`~patentsearch.models.Patent` 清單，
輸出為可直接餵給報告層畫圖的簡單資料結構（dict / list of tuples）。
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Sequence, Tuple

from patentsearch.analysis.keywords import top_keywords
from patentsearch.models import Patent, ipc_level


# ---------------------------------------------------------------- 基礎統計

def trend_by_year(patents: Sequence[Patent], date: str = "app") -> Dict[int, int]:
    """年度件數趨勢。date='app' 用申請年、'pub' 用公開/公告年。"""
    counter: Counter = Counter()
    for p in patents:
        year = p.app_year if date == "app" else p.pub_year
        if year:
            counter[year] += 1
    if not counter:
        return {}
    lo, hi = min(counter), max(counter)
    return {y: counter.get(y, 0) for y in range(lo, hi + 1)}


def top_applicants(patents: Sequence[Patent], top_n: int = 15) -> List[Tuple[str, int]]:
    counter: Counter = Counter()
    for p in patents:
        for a in set(_norm_name(a) for a in p.applicants if a.strip()):
            counter[a] += 1
    return counter.most_common(top_n)


def top_inventors(patents: Sequence[Patent], top_n: int = 15) -> List[Tuple[str, int]]:
    counter: Counter = Counter()
    for p in patents:
        for i in set(_norm_name(i) for i in p.inventors if i.strip()):
            counter[i] += 1
    return counter.most_common(top_n)


def ipc_distribution(patents: Sequence[Patent], level: str = "subclass",
                     top_n: int = 15) -> List[Tuple[str, int]]:
    """IPC 技術分類分布（每件專利同一分類只計一次）。"""
    counter: Counter = Counter()
    for p in patents:
        codes = {ipc_level(c, level) for c in p.ipc if c.strip()}
        counter.update(c for c in codes if c)
    return counter.most_common(top_n)


def country_distribution(patents: Sequence[Patent]) -> List[Tuple[str, int]]:
    counter = Counter((p.country or "未知") for p in patents)
    return counter.most_common()


# ---------------------------------------------------------------- 佈局與熱點

def applicant_ipc_matrix(
    patents: Sequence[Patent], top_applicants_n: int = 10, top_ipc_n: int = 10,
    level: str = "subclass",
) -> Tuple[List[str], List[str], List[List[int]]]:
    """專利佈局矩陣：主要申請人 × 主要 IPC 的件數矩陣。

    回傳 (申請人列表, IPC列表, matrix[row=申請人][col=IPC])。
    """
    apps = [a for a, _ in top_applicants(patents, top_applicants_n)]
    ipcs = [c for c, _ in ipc_distribution(patents, level, top_ipc_n)]
    app_idx = {a: i for i, a in enumerate(apps)}
    ipc_idx = {c: i for i, c in enumerate(ipcs)}
    matrix = [[0] * len(ipcs) for _ in apps]
    for p in patents:
        p_apps = {_norm_name(a) for a in p.applicants} & set(apps)
        p_ipcs = {ipc_level(c, level) for c in p.ipc} & set(ipcs)
        for a in p_apps:
            for c in p_ipcs:
                matrix[app_idx[a]][ipc_idx[c]] += 1
    return apps, ipcs, matrix


def year_ipc_hotspot(
    patents: Sequence[Patent], top_ipc_n: int = 10, level: str = "subclass",
) -> Tuple[List[int], List[str], List[List[int]]]:
    """技術熱點：年度 × 主要 IPC 的件數矩陣（觀察熱區隨時間移動）。"""
    ipcs = [c for c, _ in ipc_distribution(patents, level, top_ipc_n)]
    ipc_idx = {c: i for i, c in enumerate(ipcs)}
    per_year: Dict[int, List[int]] = defaultdict(lambda: [0] * len(ipcs))
    for p in patents:
        year = p.best_year()
        if not year:
            continue
        for c in {ipc_level(c, level) for c in p.ipc}:
            if c in ipc_idx:
                per_year[year][ipc_idx[c]] += 1
    if not per_year:
        return [], ipcs, []
    lo, hi = min(per_year), max(per_year)
    years = list(range(lo, hi + 1))
    matrix = [per_year.get(y, [0] * len(ipcs)) for y in years]
    return years, ipcs, matrix


def emerging_tech(
    patents: Sequence[Patent], recent_years: int = 3, level: str = "subclass",
    min_recent: int = 3,
) -> List[Tuple[str, int, int, float]]:
    """新興技術熱點：比較「近 N 年」與「前一個 N 年」各 IPC 件數的成長。

    回傳 [(IPC, 近期件數, 前期件數, 成長率)]，依成長率排序。
    成長率 = (近期 - 前期) / max(前期, 1)。
    """
    years = [p.best_year() for p in patents if p.best_year()]
    if not years:
        return []
    latest = max(years)
    recent_lo = latest - recent_years + 1
    prev_lo = recent_lo - recent_years

    recent_c: Counter = Counter()
    prev_c: Counter = Counter()
    for p in patents:
        y = p.best_year()
        if not y:
            continue
        codes = {ipc_level(c, level) for c in p.ipc if c.strip()}
        if recent_lo <= y <= latest:
            recent_c.update(codes)
        elif prev_lo <= y < recent_lo:
            prev_c.update(codes)

    rows = []
    for code, rc in recent_c.items():
        if rc < min_recent:
            continue
        pc = prev_c.get(code, 0)
        growth = (rc - pc) / max(pc, 1)
        rows.append((code, rc, pc, growth))
    rows.sort(key=lambda r: (-r[3], -r[1]))
    return rows


def _norm_name(name: str) -> str:
    return " ".join((name or "").split())


# ---------------------------------------------------------------- 彙整

@dataclass
class TopicAnalysis:
    """單一主題的完整分析結果（報告層直接取用）。"""

    topic: str
    total: int
    year_range: Tuple[Optional[int], Optional[int]]
    trend_app: Dict[int, int]
    trend_pub: Dict[int, int]
    applicants: List[Tuple[str, int]]
    inventors: List[Tuple[str, int]]
    ipc_dist: List[Tuple[str, int]]
    ipc_section_dist: List[Tuple[str, int]]
    countries: List[Tuple[str, int]]
    layout_matrix: Tuple[List[str], List[str], List[List[int]]]
    hotspot: Tuple[List[int], List[str], List[List[int]]]
    emerging: List[Tuple[str, int, int, float]]
    keywords: List[Tuple[str, int]]
    new_patents: List[Patent] = field(default_factory=list)
    patents: List[Patent] = field(default_factory=list)


def analyze_topic(
    topic: str,
    patents: Sequence[Patent],
    new_patents: Sequence[Patent] = (),
    search_keywords: Sequence[str] = (),
    recent_years: int = 3,
) -> TopicAnalysis:
    """對一個主題的專利集合做完整分析。"""
    years = [p.best_year() for p in patents if p.best_year()]
    texts = [f"{p.title}\n{p.abstract}" for p in patents]
    return TopicAnalysis(
        topic=topic,
        total=len(patents),
        year_range=(min(years) if years else None, max(years) if years else None),
        trend_app=trend_by_year(patents, "app"),
        trend_pub=trend_by_year(patents, "pub"),
        applicants=top_applicants(patents, 15),
        inventors=top_inventors(patents, 15),
        ipc_dist=ipc_distribution(patents, "subclass", 15),
        ipc_section_dist=ipc_distribution(patents, "section", 8),
        countries=country_distribution(patents),
        layout_matrix=applicant_ipc_matrix(patents, 10, 10),
        hotspot=year_ipc_hotspot(patents, 10),
        emerging=emerging_tech(patents, recent_years=recent_years),
        keywords=top_keywords(texts, top_n=30, exclude=search_keywords),
        new_patents=list(new_patents),
        patents=list(patents),
    )
