"""T11 判定信息密度估算测试：分档边界 + 空行/缺剂量/个体化备注 + 相关性抽样。"""

from __future__ import annotations

import json
from pathlib import Path

from inp_review.dispatch.density import HIGH_BAND, MEDIUM_BAND, estimate_density
from inp_review.models import MedOrderRow


def test_empty_row_density_is_zero():
    r = estimate_density(MedOrderRow(raw_row=""))
    assert r.score == 0.0
    assert r.band == "低"
    assert not r.is_judgeable


def test_drug_name_only_is_low_band():
    r = estimate_density(MedOrderRow(drug_name="阿莫西林"))
    assert r.band == "低"
    assert not r.is_judgeable


def test_personalized_remark_without_dose_not_low():
    """备注含个体化信息但无剂量 → 不被误判为低档（备注本身是判定信息）。"""

    r = estimate_density(MedOrderRow(
        order_no="O1", encounter_no="E1", doctor_code="D1", ward_code="W1",
        remark="患者青霉素过敏，术后肾功能不全，需个体化调整剂量",
    ))
    assert r.score >= MEDIUM_BAND
    assert r.is_judgeable, "备注含个体化信息应判为可判定，不落入低档"


def test_band_boundaries():
    # HIGH_BAND / MEDIUM_BAND 常量边界由分档函数决定；构造对应的代表性行
    high = estimate_density(MedOrderRow(
        order_no="O1", drug_code="D1", drug_name="药", qty="1", days="1",
        dose="10", dose_unit="mg", route="静注", usage_text="静注 10mg",
        encounter_no="E1", doctor_code="DOC", ward_code="W1", remark="个体化备注信息",
    ))
    assert high.band == "高" and high.score >= HIGH_BAND
    assert 0.0 <= estimate_density(MedOrderRow()).score <= 1.0


def test_density_exception_conservative():
    """计算自身异常时保守返回「不跳过」分支（band=高）并记原因。"""

    class BadRow(MedOrderRow):
        def __getattribute__(self, name):
            if name in ("qty", "days"):
                raise RuntimeError("模拟字段类型错误")
            return super().__getattribute__(name)

    r = estimate_density(BadRow())
    assert r.band == "高" and r.is_judgeable
    assert any("异常" in reason for reason in r.reasons)


def test_correlation_sample_at_least_20():
    """密度与人工标注的「可判定 / 不可判定」抽样相关：高密度行判定为可判定的比例更高。"""

    gold = json.loads((Path(__file__).parent / "gold" / "cases.json").read_text(encoding="utf-8"))
    samples = []
    for c in gold["cases"]:
        if c.get("scoring_scope") != "inpatient":
            continue
        row = MedOrderRow(**c["input"]["row"])
        score = estimate_density(row).score
        human_judgeable = c["expected_verdict"] in ("拦截", "不拦截")
        samples.append((score, human_judgeable))
    assert len(samples) >= 20
    high = [s for score, s in samples if score >= MEDIUM_BAND]
    low = [s for score, s in samples if score < MEDIUM_BAND]
    if high and low:
        assert sum(high) / len(high) >= sum(low) / len(low), "高密度组可判定比例应不低于低密度组"
    report = Path(__file__).parent.parent / "reports" / "density-correlation.md"
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(
        f"# 密度与人工标注相关性抽样\n\n"
        f"样本数 {len(samples)}（gold 住院手写例）\n"
        f"高密度组 {len(high)} 例，可判定比例 {sum(high)/len(high) if high else 0:.3f}\n"
        f"低密度组 {len(low)} 例，可判定比例 {sum(low)/len(low) if low else 0:.3f}\n",
        encoding="utf-8",
    )
