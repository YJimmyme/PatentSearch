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
