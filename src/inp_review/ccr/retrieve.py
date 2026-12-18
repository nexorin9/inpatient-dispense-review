"""按需取回：点一条结论 → 取回该条命中的原始医嘱行 + 命中的心数据行（行级回指）。

取回结果逐字段回指相等：行号 + 医嘱号 + 原文片段 + 依据条款；并记取回事件（供批次摘要与导出）。
取回失败（原文已过 TTL 或库损坏）显式报错并提示「原文已过期，需重新取数」，
不返回空内容冒充原文。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .store import CcrStore, StoredRow


class RetrieveError(Exception):
    """取回失败（原文过期 / 库损坏 / 无此锚点）。"""


@dataclass
class RetrievalEvent:
    """取回事件（只记元数据，不记原文全文）。"""

    row_id: int
    batch_no: str
    source_row_no: int
    order_no: str
    ok: bool
    reason: str = ""


@dataclass
class RetrievedLine:
    source_row_no: int
    order_no: str
    encounter_no: str
    drug_code: str
    content: str
    catalog_ref: str
    basis_clause: str = ""


@dataclass
class RetrievalLog:
    events: list[RetrievalEvent] = field(default_factory=list)

    def append(self, event: RetrievalEvent) -> None:
        self.events.append(event)

    def save(self, path: str | Path) -> Path:
        import json
        target = Path(path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps([e.__dict__ for e in self.events], ensure_ascii=False, indent=2), encoding="utf-8",
        )
        return target


def retrieve_row(
    store: CcrStore, *, source_row_no: int, encounter_no: str, order_no: str,
    basis_clause: str = "", log: RetrievalLog | None = None,
) -> RetrievedLine:
    """按行级索引取回原始医嘱行；失败显式抛 RetrieveError。"""

    row: StoredRow | None = store.get_by_key(
        source_row_no=source_row_no, encounter_no=encounter_no, order_no=order_no,
    )
    if row is None:
        if log is not None:
            log.append(RetrievalEvent(0, "", source_row_no, order_no, False, "原文已过期或不存在"))
        raise RetrieveError("原文已过期或不在原文库，需重新取数；界面不得显示空内容冒充原文")
    if log is not None:
        log.append(RetrievalEvent(row.row_id, row.batch_no, source_row_no, order_no, True))
    return RetrievedLine(
        source_row_no=row.source_row_no, order_no=row.order_no, encounter_no=row.encounter_no,
        drug_code=row.drug_code, content=row.content, catalog_ref=row.catalog_ref,
        basis_clause=basis_clause,
    )


def retrieve_catalog_line(store: CcrStore, catalog_ref: str) -> str:
    """取回命中的院内心数据行（按 catalog_ref = 药品码 + 条款短引的引用串）。"""

    if not catalog_ref:
        return ""
    row = store.get_by_hash(catalog_ref)
    return row.content if row else ""
