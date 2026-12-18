"""规则包模型：规则 id / 依据 / 原文摘录 / 判定算子 / 可判定性 / 分级口径 / 机构确认状态 / 版本。

依据 R16（国卫办医发〔2018〕14号 第八条）：审方规则应由医疗机构制定或经审核确认，
并有明确临床用药依据来源。因此每条规则带 basis 与 institution_confirmed 状态；
未确认规则包只产「待确认条目」，不产阻断结论（fail-closed，不默认合规）。
"""

from __future__ import annotations

from dataclasses import dataclass

from ..models import Basis


@dataclass(frozen=True)
class Rule:
    """一条规则包元数据（依据来自 spec.md §3 已核对原文）。"""

    id: str
    name: str
    basis: Basis
    operator: str
    decidable: bool
    severity: str
    institution_confirmed: bool = False
    estimated: bool = False  # 依据缺口标「经验推断」，不得混进硬规则

    @classmethod
    def from_mapping(cls, data: dict) -> "Rule":
        b = data.get("basis", {})
        basis = Basis(
            doc=str(b.get("doc", "")),
            doc_no=str(b.get("doc_no", "")),
            clause=str(b.get("clause", "")),
            quote=str(b.get("quote", "")),
        )
        return cls(
            id=str(data["id"]),
            name=str(data.get("name", "")),
            basis=basis,
            operator=str(data.get("operator", "")),
            decidable=bool(data.get("decidable", False)),
            severity=str(data.get("severity", "提示")),
            institution_confirmed=bool(data.get("institution_confirmed", False)),
            estimated=bool(b.get("estimated", False)),
        )


@dataclass(frozen=True)
class RulePack:
    """一个版本的规则包。"""

    version: str
    rules: tuple[Rule, ...]
    institution_confirmed: bool = False

    def get(self, rule_id: str) -> Rule | None:
        for rule in self.rules:
            if rule.id == rule_id:
                return rule
        return None

    @property
    def hard_rules(self) -> tuple[Rule, ...]:
        """可判定且非经验推断的规则（可产阻断结论）。"""

        return tuple(r for r in self.rules if r.decidable and not r.estimated)

    @property
    def confirmed(self) -> bool:
        return self.institution_confirmed and all(r.institution_confirmed for r in self.rules)

    def assert_basis_complete(self) -> None:
        """载入时校验：每条规则依据字段非空（含经验推断项也要写明缺口）。"""

        for r in self.rules:
            b = r.basis
            if not (b.doc and b.doc_no and b.clause):
                raise ValueError(f"规则 {r.id} 依据不全：{b!r}")
