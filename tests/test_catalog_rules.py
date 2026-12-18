"""T7 目录 join 类规则测试：R4/R5/R8/R13，查不到即不可判定。"""

from __future__ import annotations

from inp_review.models import MedOrderRow, VerdictKind
from inp_review.rules.catalog_rules import check_r13, check_r4, check_r5, check_r8


def row(**kw):
    base = dict(encounter_no="<E>", order_no="<O>", drug_code="D1", drug_name="示例药",
                qty="1", usage_text="静注 10mg", doctor_code="<DOC>", ward_code="<WARD>")
    base.update(kw)
    return MedOrderRow(**base)


def test_r4_join_and_undecidable():
    entry = {"drug_code": "D1", "drug_class": "抗菌药物", "antibiotic_level": "特殊使用级"}
    hit = check_r4(row(), entry, {"ward_auth": {"<WARD>": ["非限制使用级"]}})
    assert hit.kind is VerdictKind.HIT
    assert hit.basis.doc_no == "国卫医发〔2018〕8号"
    clear = check_r4(row(), entry, {"ward_auth": {"<WARD>": ["特殊使用级"]}})
    assert clear.kind is VerdictKind.CLEAR
    # 病区授权台账查不到 → 不可判定，不默认无授权
    undec = check_r4(row(), entry, {"ward_auth": {}})
    assert undec.kind is VerdictKind.UNDECIDABLE
    # 目录无分级字段 → 不可判定
    assert check_r4(row(), {"drug_code": "D1", "drug_class": "抗菌药物", "antibiotic_level": ""}, {}).kind is VerdictKind.UNDECIDABLE
    assert check_r4(row(), {"drug_code": "D1", "drug_class": "普通药品", "antibiotic_level": ""}, {}) is None


def test_r5_authority_join():
    entry = {"drug_code": "D1", "drug_class": "麻醉药品"}
    assert check_r5(row(), entry, {"roster": {"<DOC>": "普通处方权"}}).kind is VerdictKind.HIT
    assert check_r5(row(), entry, {"roster": {"<DOC>": "麻醉药品处方权"}}).kind is VerdictKind.CLEAR
    assert check_r5(row(), entry, {"roster": {}}).kind is VerdictKind.UNDECIDABLE
    assert check_r5(row(), entry, {"roster": {"<DOC>": "表述含混"}}).kind is VerdictKind.UNDECIDABLE
    assert check_r5(row(), {"drug_class": "普通药品"}, {}).kind is VerdictKind.CLEAR


def test_r8_skin_test_join():
    entry = {"drug_code": "D1", "skin_test_required": True}
    assert check_r8(row(), entry, {"skin_test": {"D1": "v1"}}).kind is VerdictKind.HIT
    assert check_r8(row(remark="皮试阴性"), entry, {"skin_test": {"D1": "v1"}}).kind is VerdictKind.CLEAR
    assert check_r8(row(), entry, {"skin_test_version_conflict": True}).kind is VerdictKind.UNDECIDABLE
    assert check_r8(row(), {"drug_code": "D1", "skin_test_required": False}, {"skin_test": {}}).kind is VerdictKind.CLEAR


def test_r13_required_fields():
    assert check_r13(row(doctor_code="")).kind is VerdictKind.HIT
    assert check_r13(row(order_time="")).kind is VerdictKind.HIT
    assert check_r13(row(usage_text="")).kind is VerdictKind.HIT
    assert check_r13(row(order_time="2026-11-21 07:10")).kind is VerdictKind.CLEAR


def test_subset_confusion_matrix_numbers(tmp_path):
    """在金标准的 R4/R5/R8/R13 子集上跑，precision/recall/拒判率三数可算。"""

    from inp_review.rules.regression import run_gold

    matrix = run_gold()
    subgroup = [m for m in matrix.as_dict()["misjudged"] if m["rule"] in ("R4", "R5", "R8", "R13")]
    assert subgroup == [], subgroup
    assert matrix.precision >= 0.92 and matrix.recall >= 0.85
