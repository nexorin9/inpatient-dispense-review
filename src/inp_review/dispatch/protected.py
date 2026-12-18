"""受保护行识别与 fail-closed。

源产品主路径第二段（headroom/transforms/smart_crusher.py，issue #1705）：
命中关键内容的行必须逐字保住，保不住就交出未压缩原文（fail closed）。
在药事场景即「命中规则的行 + 患者特异性备注行不得被改写或丢字」——
这是药事留痕可被检查的前提。

受保护集合在门控**之后**计算：被门控跳过的行不得又被判为受保护（两条路径互斥）。
"""

from __future__ import annotations

from dataclasses import dataclass

from ..models import MedOrderRow, Verdict, VerdictKind


@dataclass(frozen=True)
class ProtectedLine:
    """一条受保护行：原文逐字 + 保护理由。"""

    text: str
    source_row_no: int
    reason: str

    @property
    def reason_kind(self) -> str:
        return self.reason.split("：", 1)[0]


# 患者特异性备注：含个体化信息（剂量调整、过敏史、基因型、合并用药、术后状态等）
PATIENT_SPECIFIC_HINTS = ("过敏", "皮试", "肾功能", "肝功能", "基因", "术后", "孕", "哺乳",
                          "老年", "儿童", "合并用药", "剂量调整", "个体化", "䶮")


def is_patient_specific(row: MedOrderRow) -> bool:
    text = f"{row.remark} {row.usage_text}"
    return any(hint in text for hint in PATIENT_SPECIFIC_HINTS)


def protect_rows(rows: list[MedOrderRow], verdicts_by_row: dict[int, list[Verdict]]) -> list[ProtectedLine]:
    """从**门控保留**的行里挑出受保护行（命中规则行 / 患者特异性备注行）。

    verdicts_by_row 的 key 是 source_row_no；命中（HIT）或不可判定（UNDECIDABLE）都算命中规则，
    因为「判不了」的行同样不能丢字。
    """

    protected: list[ProtectedLine] = []
    for row in rows:
        hits = verdicts_by_row.get(row.source_row_no, [])
        matched = [v.rule_id for v in hits if v.kind in (VerdictKind.HIT, VerdictKind.UNDECIDABLE)]
        if matched:
            protected.append(ProtectedLine(
                text=row.raw_row, source_row_no=row.source_row_no,
                reason=f"命中规则：{','.join(matched)}",
            ))
        elif is_patient_specific(row):
            protected.append(ProtectedLine(
                text=row.raw_row, source_row_no=row.source_row_no,
                reason="患者特异性备注：含个体化用药信息",
            ))
    return protected


def fail_closed(original: str, transformed: str | None, line: ProtectedLine) -> str:
    """受保护内容保不住时返回未压缩原文，不丢字、不静默降级。

    「保不住」= transformed 为 None / 空 / 与原文不一致（缺字、被改写、被近似顶替）。
    """

    if transformed is None or transformed == "":
        return original
    if transformed != line.text:
        return original
    return transformed


def protect_with_fail_closed(
    rows: list[MedOrderRow], verdicts_by_row: dict[int, list[Verdict]],
    transform=lambda text: text,
) -> list[tuple[ProtectedLine, str]]:
    """一条龙：识别受保护行 → 尝试改写 → 保不住就交原文（逐字）。

    transform 默认恒等（本产品不改写原文，仅做保留）；传入有损变换可验证 fail-closed。
    """

    out: list[tuple[ProtectedLine, str]] = []
    for line in protect_rows(rows, verdicts_by_row):
        try:
            transformed = transform(line.text)
        except Exception:  # noqa: BLE001 - 变换异常也视为保不住，交原文
            transformed = None
        out.append((line, fail_closed(line.text, transformed, line)))
    return out


def assert_no_gate_overlap(
    protected_row_nos: set[int], skipped_row_nos: set[int],
) -> None:
    """断言门控跳过与受保护两路径互斥（被跳过的行不得又被判受保护）。"""

    overlap = protected_row_nos & skipped_row_nos
    if overlap:
        raise AssertionError(f"门控跳过与受保护行重叠：{sorted(overlap)}")
