"""形态分派器：按行的结构特征分三路（药品行 / 备注散文 / 院内心数据），形态不明走第四路。

分派依据必须可判定的结构特征（列名集合、字段完整度、文本密度），不靠关键词猜测。
"""

from __future__ import annotations

from dataclasses import dataclass

from ..models import MedOrderRow, RowForm


@dataclass
class DispatchEntry:
    """一行 + 归类形态 + 归类理由。"""

    row: MedOrderRow
    form: RowForm
    reason: str


def classify(row: MedOrderRow) -> tuple[RowForm, str]:
    """判定单行的形态（结构特征，不猜）。"""

    has_drug = bool(row.drug_code or row.drug_name)
    has_clinical = bool(row.dose or row.qty or row.days or row.usage_text)
    has_text = bool(row.remark or row.usage_text)

    if has_drug and has_clinical:
        return RowForm.DRUG_ORDER, "含药品标识且含剂量/数量/用法等临床字段"
    if has_drug:
        return RowForm.DRUG_ORDER, "含药品标识但临床字段不全"
    if has_text:
        return RowForm.REMARK_PROSE, "无药品标识，仅有自由文本"
    if not row.raw_row:
        return RowForm.UNDETERMINED, "整行为空"
    return RowForm.UNDETERMINED, "列名集合与已知形态都不匹配"


def dispatch_rows(rows: list[MedOrderRow]) -> list[DispatchEntry]:
    """逐行分派；返回条目数恒等于输入行数（不多不少）。"""

    return [DispatchEntry(row=row, form=form, reason=reason) for row, (form, reason) in ((r, classify(r)) for r in rows)]
