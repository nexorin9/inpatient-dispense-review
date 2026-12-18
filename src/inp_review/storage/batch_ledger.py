"""批次账本地持久化：批次状态 / 条目状态 / 回执号 / 目录版本，跨天可查。

药师次日要能回看昨日批次，药事检查要能追溯 —— 这是批次账存在的理由。
批次账与原文库分库，原文过期不影响账（T17 清理只删原文库）。
"""

from __future__ import annotations

import json
import sqlite3
import time
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass
class BatchRecord:
    batch_no: str
    pulled_at: float
    item_count: int
    agreement: float
    catalog_version: str
    status: str
    summary_json: str = ""


@dataclass
class ItemRecord:
    batch_no: str
    order_no: str
    rule_id: str
    state: str
    pharmacist: str = ""
    confirmed_at: str = ""
    receipt_no: str = ""
    basis_clause: str = ""


class BatchLedger:
    """本地 SQLite 批次账（与 ccr 原文库物理分库）。"""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.db_path), timeout=30)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS batches (
                batch_no TEXT PRIMARY KEY, pulled_at REAL, item_count INTEGER,
                agreement REAL, catalog_version TEXT, status TEXT, summary_json TEXT
            )
        """)
        self.conn.execute("""
            CREATE TABLE IF NOT EXISTS items (
                batch_no TEXT, order_no TEXT, rule_id TEXT, state TEXT,
                pharmacist TEXT, confirmed_at TEXT, receipt_no TEXT, basis_clause TEXT,
                PRIMARY KEY(batch_no, order_no, rule_id)
            )
        """)
        self.conn.commit()

    def save_batch(self, batch: BatchRecord, items: list[ItemRecord]) -> None:
        self.conn.execute(
            """INSERT OR REPLACE INTO batches
               (batch_no, pulled_at, item_count, agreement, catalog_version, status, summary_json)
               VALUES (?,?,?,?,?,?,?)""",
            (batch.batch_no, batch.pulled_at, batch.item_count, batch.agreement,
             batch.catalog_version, batch.status, batch.summary_json),
        )
        for item in items:
            self.conn.execute(
                """INSERT OR REPLACE INTO items
                   (batch_no, order_no, rule_id, state, pharmacist, confirmed_at, receipt_no, basis_clause)
                   VALUES (?,?,?,?,?,?,?,?)""",
                (item.batch_no, item.order_no, item.rule_id, item.state, item.pharmacist,
                 item.confirmed_at, item.receipt_no, item.basis_clause),
            )
        self.conn.commit()

    def get_batch(self, batch_no: str) -> BatchRecord | None:
        r = self.conn.execute("SELECT * FROM batches WHERE batch_no=?", (batch_no,)).fetchone()
        return self._to_batch(r) if r else None

    def items_of(self, batch_no: str) -> list[ItemRecord]:
        rows = self.conn.execute("SELECT * FROM items WHERE batch_no=?", (batch_no,)).fetchall()
        return [ItemRecord(**{k: r[k] for k in ItemRecord.__dataclass_fields__}) for r in rows]

    def by_date(self, yyyy_mm_dd: str) -> list[BatchRecord]:
        """按日期检索昨日批次（pulled_at 为 Unix 时间戳）。"""

        import datetime as dt

        day = dt.datetime.strptime(yyyy_mm_dd, "%Y-%m-%d")
        start = day.timestamp()
        end = (day + dt.timedelta(days=1)).timestamp()
        rows = self.conn.execute(
            "SELECT * FROM batches WHERE pulled_at>=? AND pulled_at<? ORDER BY pulled_at", (start, end),
        ).fetchall()
        return [self._to_batch(r) for r in rows]

    @staticmethod
    def _to_batch(r: sqlite3.Row) -> BatchRecord:
        return BatchRecord(**{k: r[k] for k in BatchRecord.__dataclass_fields__})

    def survives_ccr_cleanup(self, ccr_db: Path) -> bool:
        """原文库清理后批次账仍完整（分库管理）。"""

        return self.db_path.exists() and self.db_path != Path(ccr_db)

    def close(self) -> None:
        self.conn.close()
