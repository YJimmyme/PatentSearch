"""標準化的專利資料模型與欄位正規化工具。

各檢索來源（GPSS、PatentsView…）取回的原始資料一律轉成 :class:`Patent`，
後續的儲存、分析、報告都只面對這個統一格式。
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from typing import List, Optional


@dataclass
class Patent:
    """單筆專利的標準化欄位。"""

    source: str                 # 來源代碼，例如 gpss / patentsview / localjson
    doc_id: str                 # 公開/公告號或專利號（來源內唯一）
    title: str = ""
    abstract: str = ""
    applicants: List[str] = field(default_factory=list)
    inventors: List[str] = field(default_factory=list)
    ipc: List[str] = field(default_factory=list)   # IPC/CPC 分類號
    app_date: str = ""          # 申請日 YYYY-MM-DD（未知則空字串）
    pub_date: str = ""          # 公開/公告日 YYYY-MM-DD
    country: str = ""           # 公告國別，例如 TW / US / JP
    kind: str = ""              # 案件種類，例如 A（公開）、B（公告）
    url: str = ""               # 原始檢索系統連結
    raw: dict = field(default_factory=dict)  # 來源原始資料（除錯用）

    @property
    def app_year(self) -> Optional[int]:
        return _year_of(self.app_date)

    @property
    def pub_year(self) -> Optional[int]:
        return _year_of(self.pub_date)

    def best_year(self) -> Optional[int]:
        """優先取申請年，沒有再取公開/公告年。"""
        return self.app_year or self.pub_year

    def to_row(self) -> dict:
        d = asdict(self)
        d["applicants"] = "; ".join(self.applicants)
        d["inventors"] = "; ".join(self.inventors)
        d["ipc"] = "; ".join(self.ipc)
        d["raw"] = json.dumps(self.raw, ensure_ascii=False)
        return d


def _year_of(date_str: str) -> Optional[int]:
    m = re.match(r"^(\d{4})", date_str or "")
    if not m:
        return None
    year = int(m.group(1))
    return year if 1800 <= year <= 2200 else None


def normalize_date(value) -> str:
    """把各種常見日期寫法正規化成 YYYY-MM-DD。

    支援：20230105、2023/01/05、2023-01-05、2023.01.05、
    民國年 1120105（7 碼）。無法辨識時回傳空字串。
    """
    if value is None:
        return ""
    s = str(value).strip()
    if not s or s in {"0", "-"}:
        return ""
    s = s.replace("/", "").replace("-", "").replace(".", "")
    if not s.isdigit():
        return ""
    if len(s) == 7:  # 民國年，例如 1120105
        year = int(s[:3]) + 1911
        s = f"{year}{s[3:]}"
    if len(s) == 8:
        y, m, d = s[:4], s[4:6], s[6:8]
    elif len(s) == 6:
        y, m, d = s[:4], s[4:6], "01"
    elif len(s) == 4:
        y, m, d = s, "01", "01"
    else:
        return ""
    if not (1800 <= int(y) <= 2200 and 1 <= int(m) <= 12 and 1 <= int(d) <= 31):
        return ""
    return f"{y}-{m}-{d}"


def split_multi(value) -> List[str]:
    """把「A;B」「A；B」「A|B」等多值欄位切成清單並去除空白。"""
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        items = []
        for v in value:
            items.extend(split_multi(v))
        return items
    s = str(value)
    parts = re.split(r"[;；|\n]+", s)
    return [p.strip() for p in parts if p.strip()]


_IPC_RE = re.compile(
    r"^([A-H])\s*(\d{2})\s*([A-Z])?\s*-?\s*(\d{1,4})?\s*/?\s*(\d{2,6})?"
)


def normalize_ipc(code: str) -> str:
    """IPC/CPC 分類號正規化：'h01l  31/042' -> 'H01L 31/042'。"""
    s = (code or "").strip().upper()
    m = _IPC_RE.match(s)
    if not m:
        return s
    section, cls, sub, group, subgroup = m.groups()
    out = f"{section}{cls}"
    if sub:
        out += sub
    if group:
        out += f" {int(group)}"
        if subgroup:
            out += f"/{subgroup}"
    return out


def ipc_level(code: str, level: str = "subclass") -> str:
    """取 IPC 的層級代碼。

    level: section (H) / class (H01) / subclass (H01L) / group (H01L 31)
    """
    s = normalize_ipc(code)
    m = _IPC_RE.match(s)
    if not m:
        return s
    section, cls, sub, group, _ = m.groups()
    if level == "section":
        return section
    if level == "class":
        return f"{section}{cls}"
    if level == "subclass":
        return f"{section}{cls}{sub or ''}"
    if level == "group" and group:
        return f"{section}{cls}{sub or ''} {int(group)}"
    return f"{section}{cls}{sub or ''}"


# IPC section 中文名稱（報告顯示用）
IPC_SECTION_NAMES = {
    "A": "A 人類生活必需",
    "B": "B 作業、運輸",
    "C": "C 化學、冶金",
    "D": "D 紡織、造紙",
    "E": "E 固定建築物",
    "F": "F 機械工程、照明、加熱",
    "G": "G 物理",
    "H": "H 電學",
}
