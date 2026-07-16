"""檢索來源註冊表：新增來源時在這裡登記即可被 CLI 使用。"""

from __future__ import annotations

from typing import Dict, Type

from patentsearch.sources.base import PatentSource, SourceError
from patentsearch.sources.gpss import GpssSource
from patentsearch.sources.localjson import LocalJsonSource
from patentsearch.sources.patentsview import PatentsViewSource

SOURCE_REGISTRY: Dict[str, Type[PatentSource]] = {
    GpssSource.name: GpssSource,
    PatentsViewSource.name: PatentsViewSource,
    LocalJsonSource.name: LocalJsonSource,
}


def create_source(name: str, source_cfg: dict) -> PatentSource:
    cls = SOURCE_REGISTRY.get(name)
    if cls is None:
        raise SourceError(f"未知的檢索來源：{name}（可用：{', '.join(SOURCE_REGISTRY)}）")
    return cls(source_cfg)


__all__ = ["SOURCE_REGISTRY", "create_source", "PatentSource", "SourceError"]
