"""内部统一数据结构（对齐 spec.md §2.1 / §2.2）。

实体绑定三键 = encounter_no + order_no + drug_code；不接受仅凭药品名匹配。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class RowForm(str, Enum):
    """行形态 —— 与源产品按内容形态分派的同一语义，只是判定语义换成了业务语义。"""

    DRUG_ORDER = "药品行"
    REMARK_PROSE = "备注散文"
    REFERENCE = "院内心数据"
    UNDETERMINED = "无法判定"


class VerdictKind(str, Enum):
    """判定结果。"""

    HIT = "命中"
    CLEAR = "不拦截"
    UNDECIDABLE = "不可判定"


class Layer(str, Enum):
    """判定层级。"""

    RULE = "规则层"
    SEMANTIC = "语义层"
    CONFLICT = "冲突层"


@dataclass(frozen=True)
class Basis:
    """依据出处：文件 + 文号 + 条款 + 原文短引。"""

    doc: str
    doc_no: str
    clause: str
    quote: str

    @property
    def citation(self) -> str:
        return f"{self.doc}（{self.doc_no}）{self.clause}"


@dataclass
class MedOrderRow:
    """当批待发药住院医嘱行。"""

    encounter_no: str = ""
    order_no: str = ""
    drug_code: str = ""
    drug_name: str = ""
    spec: str = ""
    dose: str = ""
    dose_unit: str = ""
    route: str = ""
    qty: str = ""
    qty_unit: str = ""
    days: str = ""
    freq_code: str = ""
    usage_text: str = ""
    order_time: str = ""
    doctor_code: str = ""
    ward_code: str = ""
    remark: str = ""
    # 行级原文锚点：源表行号（1 起，Excel 行号）与原始行文本
    source_row_no: int = 0
    raw_row: str = ""
    # 归一 / 截断痕迹，回溯用
    notes: list[str] = field(default_factory=list)

    @property
    def entity_key(self) -> tuple[str, str, str]:
        return (self.encounter_no, self.order_no, self.drug_code)


@dataclass
class DrugCatalog:
    """院内药品目录条目。"""

    drug_code: str
    drug_name: str = ""
    spec: str = ""
    # 麻 / 精一 / 精二 / 毒性 / 放射性 / 抗菌 / 普通
    drug_class: str = ""
    antibiotic_level: str = ""
    skin_test_required: bool = False
    catalog_version: str = ""


@dataclass
class PrescriberAuthority:
    """处方权医师名录条目。"""

    doctor_code: str
    authority_scope: str = ""
    valid_from: str = ""
    valid_to: str = ""


@dataclass
class Verdict:
    """一条判定：命中 / 不拦截 / 不可判定，均带依据出处。"""

    rule_id: str
    rule_name: str
    kind: VerdictKind
    layer: Layer
    basis: Basis
    row: MedOrderRow
    reason: str
    extra_basis: Basis | None = None

    @property
    def order_no(self) -> str:
        return self.row.order_no

    @property
    def entity_key(self) -> tuple[str, str, str]:
        return self.row.entity_key
