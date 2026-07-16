"""極簡 HTTP 抽象：Request / Response 與常用回應工具。"""

from __future__ import annotations

import json as _json
from dataclasses import dataclass, field
from typing import Dict, List, Tuple
from urllib.parse import parse_qs


@dataclass
class Request:
    method: str
    path: str
    query: Dict[str, str] = field(default_factory=dict)
    form: Dict[str, str] = field(default_factory=dict)
    form_lists: Dict[str, List[str]] = field(default_factory=dict)  # 多值欄位
    params: Dict[str, str] = field(default_factory=dict)  # 路由參數

    @classmethod
    def from_environ(cls, environ: dict) -> "Request":
        path = environ.get("PATH_INFO", "/")
        try:
            # PEP 3333：PATH_INFO 是 latin-1 字串，還原成 UTF-8（中文主題名）
            path = path.encode("latin-1").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            pass
        query = _flatten(parse_qs(environ.get("QUERY_STRING", ""),
                                  keep_blank_values=True))
        form: Dict[str, str] = {}
        form_lists: Dict[str, List[str]] = {}
        method = environ.get("REQUEST_METHOD", "GET").upper()
        if method == "POST":
            try:
                length = int(environ.get("CONTENT_LENGTH") or 0)
            except ValueError:
                length = 0
            if length > 0:
                body = environ["wsgi.input"].read(length)
                form_lists = parse_qs(body.decode("utf-8", "replace"),
                                      keep_blank_values=True)
                form = _flatten(form_lists)
        return cls(method=method, path=path, query=query,
                   form=form, form_lists=form_lists)


def _flatten(qs: Dict[str, List[str]]) -> Dict[str, str]:
    return {k: v[0] for k, v in qs.items() if v}


@dataclass
class Response:
    body: bytes
    status: str = "200 OK"
    headers: List[Tuple[str, str]] = field(default_factory=list)

    def wsgi(self) -> Tuple[str, List[Tuple[str, str]], List[bytes]]:
        headers = list(self.headers)
        if not any(h[0].lower() == "content-length" for h in headers):
            headers.append(("Content-Length", str(len(self.body))))
        return self.status, headers, [self.body]


def html(content: str, status: str = "200 OK") -> Response:
    return Response(content.encode("utf-8"), status,
                    [("Content-Type", "text/html; charset=utf-8")])


def json(data, status: str = "200 OK") -> Response:
    return Response(_json.dumps(data, ensure_ascii=False).encode("utf-8"),
                    status, [("Content-Type", "application/json; charset=utf-8")])


def redirect(location: str) -> Response:
    # Location 標頭需為 latin-1，可含中文的路徑先做百分號編碼
    from urllib.parse import quote
    safe_loc = quote(location, safe="/?&=%#")
    return Response(b"", "303 See Other", [("Location", safe_loc)])


def file_download(content: bytes, filename: str,
                  content_type: str = "text/csv; charset=utf-8") -> Response:
    from urllib.parse import quote
    disp = f"attachment; filename*=UTF-8''{quote(filename)}"
    return Response(content, "200 OK", [("Content-Type", content_type),
                                        ("Content-Disposition", disp)])
