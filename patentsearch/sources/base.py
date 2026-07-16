"""檢索來源的共同介面。"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import List

from patentsearch.models import Patent


class SourceError(Exception):
    """檢索來源錯誤（連線失敗、金鑰無效、回應格式無法解析…）。"""


class PatentSource(ABC):
    """所有檢索來源的基底類別。

    子類別需要定義 ``name``（來源代碼）並實作 :meth:`search`。
    """

    name: str = ""

    def __init__(self, cfg: dict):
        self.cfg = cfg or {}

    @abstractmethod
    def search(self, keywords: List[str]) -> List[Patent]:
        """以關鍵字清單檢索，回傳標準化的 :class:`Patent` 清單。

        多個關鍵字之間為 OR 關係（任一命中即回傳）。
        """

    def describe_query(self, keywords: List[str]) -> str:
        """回傳這次檢索的查詢描述（記錄到 runs 表用）。"""
        return " OR ".join(keywords)
