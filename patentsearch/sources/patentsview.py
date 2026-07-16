"""USPTO PatentsView Search API 轉接器（美國專利）。

文件：https://search.patentsview.org/docs/ 。
免費申請 API key 後填入 config.yaml 的 sources.patentsview.api_key
（或環境變數 PATENTSVIEW_API_KEY）。
"""

from __future__ import annotations

import json
from typing import List

import requests

from patentsearch.models import Patent, normalize_date, normalize_ipc
from patentsearch.sources.base import PatentSource, SourceError

_FIELDS = [
    "patent_id",
    "patent_title",
    "patent_abstract",
    "patent_date",
    "patent_type",
    "assignees.assignee_organization",
    "assignees.assignee_country",
    "inventors.inventor_name_first",
    "inventors.inventor_name_last",
    "cpc_current.cpc_group_id",
    "application.filing_date",
]


class PatentsViewSource(PatentSource):
    name = "patentsview"

    def search(self, keywords: List[str]) -> List[Patent]:
        api_key = (self.cfg.get("api_key") or "").strip()
        if not api_key or api_key.startswith("YOUR_"):
            raise SourceError(
                "PatentsView 需要 API key：請至 https://patentsview.org 申請，"
                "並填入 sources.patentsview.api_key（或環境變數 PATENTSVIEW_API_KEY）。"
            )
        endpoint = self.cfg.get("endpoint") or \
            "https://search.patentsview.org/api/v1/patent/"
        size = min(int(self.cfg.get("max_results", 500)), 1000)
        query = {
            "_or": [
                clause
                for kw in keywords
                for clause in (
                    {"_text_any": {"patent_title": kw}},
                    {"_text_any": {"patent_abstract": kw}},
                )
            ]
        }
        body = {
            "q": query,
            "f": _FIELDS,
            "s": [{"patent_date": "desc"}],
            "o": {"size": size},
        }
        try:
            resp = requests.post(
                endpoint,
                headers={"X-Api-Key": api_key,
                         "Content-Type": "application/json"},
                data=json.dumps(body),
                timeout=int(self.cfg.get("timeout", 60)),
            )
        except requests.RequestException as e:
            raise SourceError(f"PatentsView API 連線失敗：{e}") from e
        if resp.status_code == 403:
            raise SourceError("PatentsView 拒絕存取（403）：請確認 API key 是否有效。")
        if resp.status_code != 200:
            raise SourceError(
                f"PatentsView 回應 {resp.status_code}：{resp.text[:300]}"
            )
        data = resp.json()
        patents = data.get("patents") or []
        return [self._to_patent(rec) for rec in patents]

    def _to_patent(self, rec: dict) -> Patent:
        assignees = [
            a.get("assignee_organization") or ""
            for a in rec.get("assignees") or []
        ]
        inventors = [
            " ".join(filter(None, [i.get("inventor_name_first"),
                                   i.get("inventor_name_last")]))
            for i in rec.get("inventors") or []
        ]
        cpc = [
            normalize_ipc(c.get("cpc_group_id") or "")
            for c in rec.get("cpc_current") or []
        ]
        app = rec.get("application") or {}
        if isinstance(app, list):  # API 可能回傳清單
            app = app[0] if app else {}
        doc_id = str(rec.get("patent_id") or "")
        return Patent(
            source=self.name,
            doc_id=f"US{doc_id}" if doc_id and not doc_id.startswith("US") else doc_id,
            title=rec.get("patent_title") or "",
            abstract=rec.get("patent_abstract") or "",
            applicants=[a for a in assignees if a],
            inventors=[i for i in inventors if i],
            ipc=[c for c in cpc if c],
            app_date=normalize_date(app.get("filing_date")),
            pub_date=normalize_date(rec.get("patent_date")),
            country="US",
            kind=rec.get("patent_type") or "",
            url=f"https://patents.google.com/patent/US{doc_id}" if doc_id else "",
            raw=rec,
        )
