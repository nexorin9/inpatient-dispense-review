"""不压缩基线 runner：全量上下文路径，可单独跑出待确认条目集合。

对拍的前提是先有一条可比的全量基线路径：不跳行、不外置、不取回，
把当批医嘱整批送进规则与语义判定，产出待确认条目集合。
没有这条基线，「压掉的会不会漏判」就无从回答。

基线与压缩路径共用同一套规则与模型调用配置，唯一差别是上下文构造方式。
无模型凭据时只跑规则层，条目集合仍可产出（用于规则层对拍）。
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

from ..adapters.file_drop import load_drug_catalog, load_orders
from ..models import Layer, MedOrderRow, VerdictKind
from ..rules.catalog_rules import CATALOG_CHECKS
from ..rules.limit_rules import LIMIT_CHECKS

ALL_CHECKS = {**CATALOG_CHECKS, **LIMIT_CHECKS}


@dataclass(frozen=True)
class BaselineItem:
    """一个待确认条目：order_no + rule_id + 依据条款（与压缩路径条目同构）。"""

    order_no: str
    rule_id: str
    basis_clause: str
    kind: str
    layer: str

    def as_dict(self) -> dict[str, str]:
        return dict(order_no=self.order_no, rule_id=self.rule_id,
                    basis_clause=self.basis_clause, kind=self.kind, layer=self.layer)

    @property
    def pair(self) -> tuple[str, str]:
        return (self.order_no, self.rule_id)


def items_from_rows(
    rows: list[MedOrderRow],
    catalog: dict,
    *,
    roster: dict | None = None,
    ward_auth: dict | None = None,
    skin_test: dict | None = None,
    context_of=None,
) -> list[BaselineItem]:
    """对一批行跑**全部**规则（不门控、不外置），产出待确认条目（命中 + 不可判定）。

    这是判定逻辑的单一真源；压缩路径（engine）与基线都调用它，
    唯一差别是「送进来的行集」：基线送全量，压缩路径送门控保留集。
    """

    items: list[BaselineItem] = []
    for row in rows:
        # 基线是「全量真实医嘱行」：不门控、不外置，但空行 / 重复表头 / 备注散文
        # 本身不是医嘱，两个路径都不该判。否则会造出假条目把一致率压低。
        notes = row.notes or []
        if "空行" in notes or "重复表头行" in notes:
            continue
        if not row.order_no or row.order_no in ("医嘱号", "医嘱编号") or not row.drug_code:
            continue
        # 备注散文（无药品码 + 无医嘱号）不是医嘱行
        if row.drug_code in ("药品编码", "药品代码"):
            continue
        ctx = dict(context_of(row)) if context_of else {}
        ctx.setdefault("roster", roster or {})
        ctx.setdefault("ward_auth", ward_auth or {})
        ctx.setdefault("skin_test", skin_test or {})
        for rule_id, check in ALL_CHECKS.items():
            try:
                verdict = check(row, catalog, ctx)
            except Exception:  # noqa: BLE001 - 单步失败记 skip，不中断批次
                continue
            if verdict is None or verdict.kind is VerdictKind.CLEAR:
                continue
            items.append(BaselineItem(
                order_no=row.order_no, rule_id=rule_id,
                basis_clause=verdict.basis.clause, kind=verdict.kind.value,
                layer=verdict.layer.value,
            ))
    return items


def run_baseline(
    orders_path: str | Path,
    catalog_path: str | Path,
    out_path: str | Path,
    **kwargs,
) -> tuple[list[BaselineItem], int]:
    """从提药单跑基线：读全量行（不门控）→ 判定 → 落 out/baseline-items.json。"""

    rows = load_orders(orders_path)
    catalog = load_drug_catalog(catalog_path)
    items = items_from_rows(rows, catalog, **kwargs)
    target = Path(out_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps([i.as_dict() for i in items], ensure_ascii=False, indent=2), encoding="utf-8")
    return items, len(rows)
