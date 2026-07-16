"""極簡路由器：'/topics/{name}/run' 樣式 → controller 函式。"""

from __future__ import annotations

import re
from typing import Callable, Dict, List, Optional, Tuple

Handler = Callable  # (app, request) -> Response


class Router:
    def __init__(self) -> None:
        self._routes: List[Tuple[str, re.Pattern, Handler]] = []

    def add(self, method: str, pattern: str, handler: Handler) -> None:
        """pattern 例：'/topics/{name}/patents'，{name} 對應一個路徑段。"""
        regex = re.sub(r"\{(\w+)\}", r"(?P<\1>[^/]+)", pattern)
        self._routes.append((method.upper(), re.compile(f"^{regex}$"), handler))

    def match(self, method: str, path: str) -> Optional[Tuple[Handler, Dict[str, str]]]:
        for m, pat, handler in self._routes:
            if m != method.upper():
                continue
            match = pat.match(path)
            if match:
                return handler, match.groupdict()
        return None
