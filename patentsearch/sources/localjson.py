"""本地 JSON 檔來源：示範資料、或匯入其他系統匯出的專利清單。

檔案格式：JSON 陣列，每筆物件使用標準欄位
（doc_id、title、abstract、applicants、inventors、ipc、
 app_date、pub_date、country、kind、url）。
關鍵字會比對 title 與 abstract（不分大小寫），任一命中即納入。
"""

from __future__ import annotations

import json
import os
from typing import List

from patentsearch.models import Patent, normalize_date, normalize_ipc, split_multi
from patentsearch.sources.base import PatentSource, SourceError


class LocalJsonSource(PatentSource):
    name = "localjson"

    def search(self, keywords: List[str]) -> List[Patent]:
        path = self.cfg.get("path") or ""
        if not path or not os.path.exists(path):
            raise SourceError(f"localjson 來源找不到檔案：{path!r}")
        with open(path, "r", encoding="utf-8") as f:
            try:
                data = json.load(f)
            except json.JSONDecodeError as e:
                raise SourceError(f"{path} 不是有效的 JSON：{e}") from e
        if not isinstance(data, list):
            raise SourceError(f"{path} 應為 JSON 陣列。")

        lowered = [k.lower() for k in keywords]
        out: List[Patent] = []
        for rec in data:
            if not isinstance(rec, dict):
                continue
            text = f"{rec.get('title', '')} {rec.get('abstract', '')}".lower()
            if lowered and not any(k in text for k in lowered):
                continue
            out.append(self._to_patent(rec))
        return out

    def _to_patent(self, rec: dict) -> Patent:
        return Patent(
            source=self.name,
            doc_id=str(rec.get("doc_id") or rec.get("id") or ""),
            title=rec.get("title") or "",
            abstract=rec.get("abstract") or "",
            applicants=split_multi(rec.get("applicants")),
            inventors=split_multi(rec.get("inventors")),
            ipc=[normalize_ipc(c) for c in split_multi(rec.get("ipc"))],
            app_date=normalize_date(rec.get("app_date")),
            pub_date=normalize_date(rec.get("pub_date")),
            country=rec.get("country") or "",
            kind=rec.get("kind") or "",
            url=rec.get("url") or "",
            raw=rec,
        )
