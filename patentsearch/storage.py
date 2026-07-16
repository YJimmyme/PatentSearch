"""SQLite 儲存層：專利去重、新案偵測、檢索歷史。"""

from __future__ import annotations

import json
import os
import sqlite3
from datetime import datetime, timezone
from typing import Iterable, List, Optional

from patentsearch.models import Patent

_SCHEMA = """
CREATE TABLE IF NOT EXISTS patents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    topic TEXT NOT NULL,
    source TEXT NOT NULL,
    doc_id TEXT NOT NULL,
    title TEXT DEFAULT '',
    abstract TEXT DEFAULT '',
    applicants TEXT DEFAULT '',
    inventors TEXT DEFAULT '',
    ipc TEXT DEFAULT '',
    app_date TEXT DEFAULT '',
    pub_date TEXT DEFAULT '',
    country TEXT DEFAULT '',
    kind TEXT DEFAULT '',
    url TEXT DEFAULT '',
    raw TEXT DEFAULT '{}',
    first_seen_at TEXT NOT NULL,
    UNIQUE(topic, source, doc_id)
);
CREATE INDEX IF NOT EXISTS idx_patents_topic ON patents(topic);

CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    topic TEXT NOT NULL,
    source TEXT NOT NULL,
    query TEXT DEFAULT '',
    fetched INTEGER DEFAULT 0,
    new_count INTEGER DEFAULT 0,
    ok INTEGER DEFAULT 1,
    message TEXT DEFAULT '',
    ran_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS topics (
    name TEXT PRIMARY KEY,
    keywords TEXT NOT NULL,          -- JSON 陣列
    sources TEXT DEFAULT '[]',        -- JSON 陣列（空 = 用所有 enabled 來源）
    created_at TEXT NOT NULL
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


class Store:
    def __init__(self, db_path: str):
        self.db_path = db_path
        parent = os.path.dirname(os.path.abspath(db_path))
        os.makedirs(parent, exist_ok=True)
        self.conn = sqlite3.connect(db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(_SCHEMA)
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> "Store":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    # ---- 專利 ----

    def upsert_patents(self, topic: str, patents: Iterable[Patent]) -> List[Patent]:
        """寫入專利，回傳「這次才新出現」的清單（依 topic+source+doc_id 去重）。"""
        new_items: List[Patent] = []
        cur = self.conn.cursor()
        for p in patents:
            if not p.doc_id:
                continue
            row = p.to_row()
            cur.execute(
                """INSERT OR IGNORE INTO patents
                   (topic, source, doc_id, title, abstract, applicants, inventors,
                    ipc, app_date, pub_date, country, kind, url, raw, first_seen_at)
                   VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    topic, p.source, p.doc_id, p.title, p.abstract,
                    row["applicants"], row["inventors"], row["ipc"],
                    p.app_date, p.pub_date, p.country, p.kind, p.url,
                    row["raw"], _now(),
                ),
            )
            if cur.rowcount > 0:
                new_items.append(p)
            else:
                # 已存在：補齊先前缺漏的欄位（例如之前沒抓到摘要）
                cur.execute(
                    """UPDATE patents SET
                         title = CASE WHEN title='' THEN ? ELSE title END,
                         abstract = CASE WHEN abstract='' THEN ? ELSE abstract END,
                         applicants = CASE WHEN applicants='' THEN ? ELSE applicants END,
                         ipc = CASE WHEN ipc='' THEN ? ELSE ipc END,
                         app_date = CASE WHEN app_date='' THEN ? ELSE app_date END,
                         pub_date = CASE WHEN pub_date='' THEN ? ELSE pub_date END
                       WHERE topic=? AND source=? AND doc_id=?""",
                    (
                        p.title, p.abstract, row["applicants"], row["ipc"],
                        p.app_date, p.pub_date, topic, p.source, p.doc_id,
                    ),
                )
        self.conn.commit()
        return new_items

    def patents_for_topic(self, topic: str) -> List[Patent]:
        rows = self.conn.execute(
            "SELECT * FROM patents WHERE topic=? ORDER BY app_date DESC, doc_id",
            (topic,),
        ).fetchall()
        return [self._row_to_patent(r) for r in rows]

    def new_patents_since(self, topic: str, since_iso: str) -> List[Patent]:
        rows = self.conn.execute(
            "SELECT * FROM patents WHERE topic=? AND first_seen_at > ? "
            "ORDER BY first_seen_at DESC",
            (topic, since_iso),
        ).fetchall()
        return [self._row_to_patent(r) for r in rows]

    @staticmethod
    def _row_to_patent(r: sqlite3.Row) -> Patent:
        def _split(s):
            return [x.strip() for x in (s or "").split(";") if x.strip()]

        try:
            raw = json.loads(r["raw"] or "{}")
        except json.JSONDecodeError:
            raw = {}
        return Patent(
            source=r["source"], doc_id=r["doc_id"], title=r["title"],
            abstract=r["abstract"], applicants=_split(r["applicants"]),
            inventors=_split(r["inventors"]), ipc=_split(r["ipc"]),
            app_date=r["app_date"], pub_date=r["pub_date"],
            country=r["country"], kind=r["kind"], url=r["url"], raw=raw,
        )

    def recent_patents(self, topic: str, limit: int = 20) -> List[Patent]:
        """最近才收錄進資料庫的案件（Web 首頁「最新收錄」用）。"""
        rows = self.conn.execute(
            "SELECT * FROM patents WHERE topic=? "
            "ORDER BY first_seen_at DESC, id DESC LIMIT ?",
            (topic, limit),
        ).fetchall()
        return [self._row_to_patent(r) for r in rows]

    def recent_patents_all(self, limit: int = 10) -> List[Patent]:
        """跨主題的最新收錄案件。"""
        rows = self.conn.execute(
            "SELECT * FROM patents ORDER BY first_seen_at DESC, id DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [self._row_to_patent(r) for r in rows]

    def query_patents(self, topic: str, q: str = "", country: str = "",
                      source: str = "", year_from: str = "", year_to: str = "",
                      limit: int = 100, offset: int = 0):
        """條件查詢專利清單，回傳 (patents, total)。

        q 會比對號碼／名稱／摘要／申請人（LIKE）。
        年度以申請年為準，無申請日時用公開/公告年。
        """
        where = ["topic=?"]
        params: list = [topic]
        if q:
            where.append("(doc_id LIKE ? OR title LIKE ? OR abstract LIKE ? "
                         "OR applicants LIKE ?)")
            like = f"%{q}%"
            params += [like, like, like, like]
        if country:
            where.append("country=?")
            params.append(country)
        if source:
            where.append("source=?")
            params.append(source)
        year_expr = ("substr(CASE WHEN app_date!='' THEN app_date "
                     "ELSE pub_date END, 1, 4)")
        if year_from:
            where.append(f"{year_expr} >= ?")
            params.append(str(year_from))
        if year_to:
            where.append(f"{year_expr} <= ?")
            params.append(str(year_to))
        cond = " AND ".join(where)
        total = self.conn.execute(
            f"SELECT COUNT(*) AS n FROM patents WHERE {cond}", params
        ).fetchone()["n"]
        rows = self.conn.execute(
            f"SELECT * FROM patents WHERE {cond} "
            "ORDER BY app_date DESC, doc_id LIMIT ? OFFSET ?",
            params + [limit, offset],
        ).fetchall()
        return [self._row_to_patent(r) for r in rows], total

    def filter_options(self, topic: str) -> dict:
        """專利清單頁篩選器的選項（國別、來源）。"""
        countries = [r["country"] for r in self.conn.execute(
            "SELECT DISTINCT country FROM patents WHERE topic=? AND country!='' "
            "ORDER BY country", (topic,))]
        sources = [r["source"] for r in self.conn.execute(
            "SELECT DISTINCT source FROM patents WHERE topic=? ORDER BY source",
            (topic,))]
        return {"countries": countries, "sources": sources}

    # ---- 主題（Web 平台建立的） ----

    def save_topic(self, name: str, keywords: List[str],
                   sources: Optional[List[str]] = None) -> None:
        self.conn.execute(
            "INSERT INTO topics (name, keywords, sources, created_at) "
            "VALUES (?,?,?,?) ON CONFLICT(name) DO UPDATE SET "
            "keywords=excluded.keywords, sources=excluded.sources",
            (name, json.dumps(list(keywords), ensure_ascii=False),
             json.dumps(list(sources or []), ensure_ascii=False), _now()),
        )
        self.conn.commit()

    def list_topics(self) -> List[dict]:
        rows = self.conn.execute(
            "SELECT * FROM topics ORDER BY created_at").fetchall()
        out = []
        for r in rows:
            out.append({
                "name": r["name"],
                "keywords": json.loads(r["keywords"] or "[]"),
                "sources": json.loads(r["sources"] or "[]") or None,
            })
        return out

    def delete_topic(self, name: str, purge_patents: bool = False) -> None:
        self.conn.execute("DELETE FROM topics WHERE name=?", (name,))
        if purge_patents:
            self.conn.execute("DELETE FROM patents WHERE topic=?", (name,))
            self.conn.execute("DELETE FROM runs WHERE topic=?", (name,))
        self.conn.commit()

    # ---- 檢索歷史 ----

    def record_run(self, topic: str, source: str, query: str,
                   fetched: int, new_count: int,
                   ok: bool = True, message: str = "") -> None:
        self.conn.execute(
            "INSERT INTO runs (topic, source, query, fetched, new_count, ok, message, ran_at) "
            "VALUES (?,?,?,?,?,?,?,?)",
            (topic, source, query, fetched, new_count, int(ok), message, _now()),
        )
        self.conn.commit()

    def last_run_time(self, topic: str) -> Optional[str]:
        row = self.conn.execute(
            "SELECT MAX(ran_at) AS t FROM runs WHERE topic=? AND ok=1", (topic,)
        ).fetchone()
        return row["t"] if row and row["t"] else None

    def topic_stats(self) -> List[dict]:
        rows = self.conn.execute(
            """SELECT topic,
                      COUNT(*) AS total,
                      MIN(app_date) AS earliest,
                      MAX(app_date) AS latest,
                      MAX(first_seen_at) AS last_seen
               FROM patents GROUP BY topic ORDER BY topic"""
        ).fetchall()
        return [dict(r) for r in rows]

    def recent_runs(self, limit: int = 20) -> List[dict]:
        rows = self.conn.execute(
            "SELECT * FROM runs ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(r) for r in rows]
