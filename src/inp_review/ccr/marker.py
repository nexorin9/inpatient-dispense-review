"""检索标记生成：格式稳定可解析，回指 (source_row_no, order_no)。

源 ccr/mod.rs:92-106 的 marker_for 用 <<ccr:HASH>>；本产品把粒度收到行级：
标记 <<row:ROWID>> 可解析回行号与医嘱号（ROWID 是原文库主键，索引表可回查）。
"""

from __future__ import annotations

import re

MARKER_RE = re.compile(r"^<<row:(\d+)>>$")


def marker_for(row_id: int) -> str:
    return f"<<row:{row_id}>>"


def parse_marker(text: str) -> int | None:
    m = MARKER_RE.match((text or "").strip())
    return int(m.group(1)) if m else None


def resolve_marker(text: str, store) -> tuple[int, str] | None:
    """解析标记并从原文库取回 (source_row_no, order_no)；失败返回 None（显式，不猜）。"""

    row_id = parse_marker(text)
    if row_id is None:
        return None
    row = store.get_by_row_id(row_id)
    if row is None:
        return None
    return (row.source_row_no, row.order_no)
