"""判定信息密度估算器。

源产品用字节臃肿度决定一段内容值不值得处理；本产品把指标改写成
「这一行带多少可判定的信息」—— 决定它值不值得进判定引擎。
"""

from __future__ import annotations

from dataclasses import dataclass, field

from ..models import MedOrderRow

# 参与判定的核心字段（缺一个就少一分判定信息）
CORE_FIELDS = ("order_no", "drug_code", "drug_name", "qty", "days")
# 判定上下文字段
IDENTITY_FIELDS = ("encounter_no", "doctor_code", "ward_code")

HIGH_BAND = 0.60
MEDIUM_BAND = 0.35


@dataclass
class DensityResult:
    """密度分 + 分档 + 字段依据。"""

    score: float
    band: str
    reasons: list[str] = field(default_factory=list)

    @property
    def is_judgeable(self) -> bool:
        return self.band != "低"


def _band(score: float) -> str:
    if score >= HIGH_BAND:
        return "高"
    if score >= MEDIUM_BAND:
        return "中"
    return "低"


def estimate_density(row: MedOrderRow) -> DensityResult:
    """估算一行医嘱的判定信息密度（0–1）。

    计算自身异常时保守返回「不跳过」分支（band 高）并记错误码，不静默丢行。
    """

    try:
        core_hit = sum(1 for f in CORE_FIELDS if getattr(row, f, ""))
        core_ratio = core_hit / len(CORE_FIELDS)

        dose_ok = 1.0 if (row.dose and row.dose_unit) else 0.0
        route_ok = 1.0 if row.route else 0.0
        usage_ok = 1.0 if row.usage_text else 0.0
        context = (dose_ok + route_ok + usage_ok) / 3.0

        identity_ratio = sum(1 for f in IDENTITY_FIELDS if getattr(row, f, "")) / len(IDENTITY_FIELDS)

        remark_len = len(row.remark or "")
        remark_specific = 1.0 if remark_len >= 4 else 0.0

        score = round(0.50 * core_ratio + 0.25 * context + 0.15 * identity_ratio + 0.10 * remark_specific, 4)
        reasons = [
            f"可判定核心字段 {core_hit}/{len(CORE_FIELDS)}",
            f"剂量单位/途径/用法完整度 {context:.2f}",
            f"身份字段（住院号/医师/病区）{identity_ratio:.2f}",
            f"备注个体化信息 {'有' if remark_specific else '无'}",
        ]
        if row.notes:
            reasons.append("行内痕迹：" + "；".join(row.notes))
        return DensityResult(score=score, band=_band(score), reasons=reasons)
    except Exception as exc:  # noqa: BLE001 - 保守不丢行
        return DensityResult(
            score=1.0,
            band="高",
            reasons=[f"密度计算异常，保守不跳过（{type(exc).__name__}）"],
        )
