"""TIPO GPSS（全球專利檢索系統）開放 API 轉接器。

GPSS 是經濟部智慧財產局的全球專利檢索系統（https://gpss.tipo.gov.tw）。
使用前請先註冊 GPSS 會員並申請「開放 API」服務取得 userCode，
API 端點與參數以 GPSS 網站「加值服務 > 開放API」的官方文件為準；
若 TIPO 調整規格，可透過設定檔的 ``extra_params`` / ``query_field``
調整送出的參數，不需要改程式。

常用資料庫代碼（databases 參數，逗號分隔）：
    TWA 本國公開、TWB 本國公告、USA/USB 美國、JPA/JPB 日本、
    EPA/EPB 歐洲、CNA/CNB 中國大陸、KRA/KRB 韓國、WO 世界組織

常用檢索欄位（query_field 參數）：
    AX 全文、TI 專利名稱、AB 摘要、CL 申請專利範圍、
    PA 申請人、IN 發明人、IC IPC 分類號
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Optional

import requests

from patentsearch.models import Patent, normalize_date, normalize_ipc, split_multi
from patentsearch.sources.base import PatentSource, SourceError

# 希望 API 回傳的欄位（公開公告號、申請號、日期、名稱、摘要、人名、分類、連結）
_DEFAULT_EXP_FLD = "PN,AN,PD,AD,TI,AB,PA,IN,IC,UR"

# 各標準欄位在 GPSS 回應中可能出現的鍵名（大小寫混用、規格改版時的別名）
_FIELD_ALIASES: Dict[str, List[str]] = {
    "doc_id": ["PN", "pn", "publication-number", "publicationNumber", "patent-number"],
    "app_no": ["AN", "an", "application-number", "applicationNumber"],
    "title": ["TI", "ti", "title", "patent-title", "invention-title"],
    "abstract": ["AB", "ab", "abstract"],
    "applicants": ["PA", "pa", "applicant", "applicants", "assignee"],
    "inventors": ["IN", "in", "inventor", "inventors"],
    "ipc": ["IC", "ic", "ipc", "classification-ipc", "ipc-class"],
    "app_date": ["AD", "ad", "application-date", "applicationDate"],
    "pub_date": ["PD", "pd", "ID", "id", "publication-date", "issue-date"],
    "url": ["UR", "ur", "url", "link"],
    "kind": ["KD", "kd", "kind", "kind-code"],
}


class GpssSource(PatentSource):
    name = "gpss"

    def search(self, keywords: List[str]) -> List[Patent]:
        user_code = (self.cfg.get("user_code") or "").strip()
        if not user_code or user_code.startswith("YOUR_"):
            raise SourceError(
                "GPSS 需要 userCode：請至 https://gpss.tipo.gov.tw 申請開放API，"
                "並填入 config.yaml 的 sources.gpss.user_code（或環境變數 GPSS_USER_CODE）。"
            )
        params = self._build_params(user_code, keywords)
        endpoint = self.cfg.get("endpoint") or \
            "https://tiponet.tipo.gov.tw/gpss1/gpsskmc/gpssapi"
        timeout = int(self.cfg.get("timeout", 60))
        try:
            resp = requests.get(endpoint, params=params, timeout=timeout)
            resp.raise_for_status()
        except requests.RequestException as e:
            raise SourceError(f"GPSS API 連線失敗：{e}") from e

        try:
            data = resp.json()
        except ValueError as e:
            snippet = resp.text[:500]
            raise SourceError(
                f"GPSS 回應不是 JSON（可能是 userCode 無效或參數錯誤）。回應開頭：{snippet}"
            ) from e

        records = _extract_records(data)
        if records is None:
            raise SourceError(
                "無法從 GPSS 回應中找到專利清單，TIPO 可能調整了回應格式；"
                f"回應頂層鍵：{list(data)[:10] if isinstance(data, dict) else type(data).__name__}"
            )
        return [self._to_patent(r) for r in records if isinstance(r, dict)]

    def _build_params(self, user_code: str, keywords: List[str]) -> Dict[str, Any]:
        query_field = self.cfg.get("query_field", "AX")
        query = " or ".join(f'"{k}"' if " " in k else k for k in keywords)
        params: Dict[str, Any] = {
            "userCode": user_code,
            "expFmt": "json",
            "expQty": min(int(self.cfg.get("max_results", 500)), 1000),
            "expFld": self.cfg.get("export_fields", _DEFAULT_EXP_FLD),
            "patDB": self.cfg.get("databases", "TWA,TWB"),
            query_field: query,
        }
        params.update(self.cfg.get("extra_params") or {})
        return params

    def _to_patent(self, rec: dict) -> Patent:
        get = lambda field: _pick(rec, _FIELD_ALIASES[field])  # noqa: E731
        doc_id = _as_text(get("doc_id")) or _as_text(get("app_no"))
        ipc_codes = [normalize_ipc(c) for c in split_multi(get("ipc"))]
        url = _as_text(get("url"))
        if not url and doc_id:
            url = ("https://gpss.tipo.gov.tw/gpsskmc/gpssbkm?."
                   f"&urlkey={doc_id}")
        return Patent(
            source=self.name,
            doc_id=doc_id,
            title=_as_text(get("title")),
            abstract=_as_text(get("abstract")),
            applicants=split_multi(get("applicants")),
            inventors=split_multi(get("inventors")),
            ipc=ipc_codes,
            app_date=normalize_date(_as_text(get("app_date"))),
            pub_date=normalize_date(_as_text(get("pub_date"))),
            country=_country_from_doc_id(doc_id),
            kind=_as_text(get("kind")),
            url=url,
            raw=rec,
        )


def _pick(rec: dict, keys: List[str]):
    """依序嘗試多個鍵名（含大小寫不敏感比對）。"""
    for k in keys:
        if k in rec and rec[k] not in (None, ""):
            return rec[k]
    lowered = {str(k).lower(): v for k, v in rec.items()}
    for k in keys:
        v = lowered.get(k.lower())
        if v not in (None, ""):
            return v
    return None


def _as_text(value) -> str:
    """GPSS 的欄位值可能是字串、{'#text': ...} 或清單，一律轉成純文字。"""
    if value is None:
        return ""
    if isinstance(value, dict):
        for key in ("#text", "text", "value", "$"):
            if key in value:
                return _as_text(value[key])
        return " ".join(_as_text(v) for v in value.values())
    if isinstance(value, (list, tuple)):
        return "; ".join(_as_text(v) for v in value)
    return str(value).strip()


def _extract_records(data) -> Optional[List[dict]]:
    """在 GPSS JSON 回應中尋找專利紀錄清單（容忍格式差異）。

    策略：深度優先走訪，找到第一個「元素是 dict 且鍵名像專利欄位」的清單。
    """
    hint_keys = {"pn", "an", "ti", "patent-number", "publication-number", "title"}

    def looks_like_patents(lst: list) -> bool:
        if not lst:
            return False
        sample = lst[0]
        if not isinstance(sample, dict):
            return False
        keys = {str(k).lower() for k in sample.keys()}
        return bool(keys & hint_keys)

    def walk(node):
        if isinstance(node, list):
            if looks_like_patents(node):
                return node
            for item in node:
                found = walk(item)
                if found is not None:
                    return found
        elif isinstance(node, dict):
            # 單筆結果時 GPSS 可能直接回 dict 而非長度 1 的清單
            for key in ("patent", "patents", "doc", "docs", "record", "records"):
                if key in node:
                    v = node[key]
                    if isinstance(v, dict):
                        v = [v]
                    if isinstance(v, list) and looks_like_patents(v):
                        return v
            for v in node.values():
                found = walk(v)
                if found is not None:
                    return found
        return None

    return walk(data)


def _country_from_doc_id(doc_id: str) -> str:
    m = re.match(r"^([A-Z]{2})", (doc_id or "").strip().upper())
    return m.group(1) if m else "TW"
