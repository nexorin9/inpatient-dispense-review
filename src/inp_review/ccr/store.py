"""原文库存储层：SQLite（WAL）+ 表结构 + 行级索引表。

源产品用本地缓存存原文、按 hash 取回（ccr/mod.rs:92-106 SqliteCcrStore 用 WAL）；
本产品把存储层重写为「行级回指」—— 存原文 + 行号 + 医嘱号，药师点一条结论
就能取回那一行原文与它命中的心数据行。

写库走参数化 SQL；同 (batch_no, source_row_no, order_no) 唯一约束，重放不增行。
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path

TTL_SECONDS = 7 * 24 * 3600  # 7 天


def compute_key(payload: bytes) -> str:
    """payload_hash：blake2b 前 24 位 hex（对齐源 compute_key 的 24 hex 稳定格式）。"""

    return hashlib.blake2b(payload, digest_size=12).hexdigest()


@dataclass
class StoredRow:
    row_id: int
    batch_no: str
    source_row_no: int
    encounter_no: str
    order_no: str
    drug_code: str
    content: str
    payload_hash: str
    created_at: float
    expire_at: float
    catalog_ref: str = ""


class CcrStore:
    """SQLite 原文库（WAL）。一个实例对应一个库文件。"""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._conn = sqlite3.connect(str(self.db_path), timeout=30)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA busy_timeout=30000")
        self._create_schema()

    def _create_schema(self) -> None:
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS ccr_rows (
                row_id INTEGER PRIMARY KEY AUTOINCREMENT,
                batch_no TEXT NOT NULL,
                source_row_no INTEGER NOT NULL,
                encounter_no TEXT NOT NULL,
                order_no TEXT NOT NULL,
                drug_code TEXT NOT NULL,
                content TEXT NOT NULL,
                payload_hash TEXT NOT NULL,
                catalog_ref TEXT NOT NULL DEFAULT '',
                created_at REAL NOT NULL,
                expire_at REAL NOT NULL,
                UNIQUE(batch_no, source_row_no, order_no)
            )
        """)
        self._conn.execute("""
            CREATE TABLE IF NOT EXISTS ccr_index (
                idx INTEGER PRIMARY KEY AUTOINCREMENT,
                row_id INTEGER NOT NULL,
                source_row_no INTEGER NOT NULL,
                encounter_no TEXT NOT NULL,
                order_no TEXT NOT NULL,
                UNIQUE(source_row_no, encounter_no, order_no)
            )
        """)
        self._conn.execute("CREATE INDEX IF NOT EXISTS idx_hash ON ccr_rows(payload_hash)")
        self._conn.commit()

    def put(
        self, *, batch_no: str, source_row_no: int, encounter_no: str, order_no: str,
        drug_code: str, content: str, catalog_ref: str = "", ttl_seconds: int = TTL_SECONDS,
    ) -> int:
        """幂等 put：同 (batch, 行号, 医嘱号) 重放返回原 row_id，不增行。"""

        payload_hash = compute_key(content.encode("utf-8"))
        now = time.time()
        cur = self._conn.execute(
            """INSERT OR IGNORE INTO ccr_rows
               (batch_no, source_row_no, encounter_no, order_no, drug_code, content,
                payload_hash, catalog_ref, created_at, expire_at)
               VALUES (?,?,?,?,?,?,?,?,?,?)""",
            (batch_no, source_row_no, encounter_no, order_no, drug_code,
             content, payload_hash, catalog_ref, now, now + ttl_seconds),
        )
        if cur.rowcount == 0:
            existing = self._conn.execute(
                "SELECT row_id, payload_hash FROM ccr_rows WHERE batch_no=? AND source_row_no=? AND order_no=?",
                (batch_no, source_row_no, order_no),
            ).fetchone()
            if existing and existing["payload_hash"] != payload_hash:
                raise ValueError(f"幂等冲突：同键内容已变（行 {source_row_no} {order_no}）")
            row_id = existing["row_id"]
        else:
            row_id = cur.lastrowid
        self._conn.execute(
            """INSERT OR IGNORE INTO ccr_index (row_id, source_row_no, encounter_no, order_no)
               VALUES (?,?,?,?)""",
            (row_id, source_row_no, encounter_no, order_no),
        )
        self._conn.commit()
        return int(row_id)

    def get_by_row_id(self, row_id: int) -> StoredRow | None:
        r = self._conn.execute("SELECT * FROM ccr_rows WHERE row_id=?", (row_id,)).fetchone()
        return self._to_row(r) if r else None

    def get_by_key(self, *, source_row_no: int, encounter_no: str, order_no: str) -> StoredRow | None:
        r = self._conn.execute(
            """SELECT c.* FROM ccr_index i JOIN ccr_rows c ON c.row_id=i.row_id
               WHERE i.source_row_no=? AND i.encounter_no=? AND i.order_no=?""",
            (source_row_no, encounter_no, order_no),
        ).fetchone()
        return self._to_row(r) if r else None

    def get_by_hash(self, payload_hash: str) -> StoredRow | None:
        r = self._conn.execute("SELECT * FROM ccr_rows WHERE payload_hash=? LIMIT 1", (payload_hash,)).fetchone()
        return self._to_row(r) if r else None

    @staticmethod
    def _to_row(r: sqlite3.Row) -> StoredRow:
        return StoredRow(**{k: r[k] for k in StoredRow.__dataclass_fields__})

    def count(self) -> int:
        return int(self._conn.execute("SELECT COUNT(*) FROM ccr_rows").fetchone()[0])

    def cleanup_expired(self, now: float | None = None) -> int:
        """7 天惰性清理：只删原文库，不删批次账 / 留痕 / reports。"""

        now = time.time() if now is None else now
        cur = self._conn.execute("DELETE FROM ccr_rows WHERE expire_at <= ?", (now,))
        removed = cur.rowcount
        self._conn.execute("DELETE FROM ccr_index WHERE row_id NOT IN (SELECT row_id FROM ccr_rows)")
        self._conn.commit()
        return removed

    def stats(self) -> dict[str, object]:
        row = self._conn.execute(
            "SELECT COUNT(*) AS n, SUM(LENGTH(content)) AS bytes FROM ccr_rows"
        ).fetchone()
        return {"rows": int(row["n"]), "content_bytes": int(row["bytes"] or 0),
                "db_bytes": self.db_path.stat().st_size if self.db_path.exists() else 0}

    def journal_mode(self) -> str:
        return str(self._conn.execute("PRAGMA journal_mode").fetchone()[0]).lower()

    def close(self) -> None:
        self._conn.close()
