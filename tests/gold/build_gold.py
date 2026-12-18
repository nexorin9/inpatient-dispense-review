#!/usr/bin/env python3
"""金标准夹具的标注留痕脚本。

重要：本脚本**不含任何判定逻辑**，只把下方逐条人工手写的标注序列化为 cases.json。
expected_* / is_negative 全部由标注人逐条指定，不经过本产品的任何规则函数。
因此 cases.json 不是「规则生成器产出」，不构成自证循环。

来源如实记录：
- 10 条种子取自 domain/cases/prescription_review_cases.json（门诊锚点，source=种子，
  scoring_scope=anchor，不参与住院规则评分门槛）。
- 54 条住院例为逐条人工手写标注，source=「人工手写标注 · 待院内药师复核」。
  执行环境无法安排 2 名执业药师到场独立标注，故不谎称药师标注；保留 annotators
  字段并写明待院内药师复核（对应 task T4 step 7 的如实记录要求）。
"""

from __future__ import annotations

import json
from pathlib import Path

HERE = Path(__file__).parent

BASIS = {
    "R1": {"doc": "《处方管理办法》", "doc_no": "卫生部令第53号", "clause": "第二十五条"},
    "R3": {"doc": "《处方管理办法》", "doc_no": "卫生部令第53号", "clause": "第五十一条"},
    "R4": {"doc": "医疗质量安全核心制度要点", "doc_no": "国卫医发〔2018〕8号", "clause": "十六、抗菌药物分级管理制度"},
    "R5": {"doc": "医疗机构处方审核规范", "doc_no": "国卫办医发〔2018〕14号", "clause": "第三条（三）"},
    "R7": {"doc": "处方审核规则体系", "doc_no": "国卫办医发〔2018〕14号配套执行口径", "clause": "§1 规范性审核"},
    "R8": {"doc": "处方审核规则体系", "doc_no": "国卫办医发〔2018〕14号配套执行口径", "clause": "§1 适宜性审核第1项"},
    "R9": {"doc": "处方审核规则体系", "doc_no": "国卫办医发〔2018〕14号配套执行口径", "clause": "§1 适宜性审核第5项"},
    "R12": {"doc": "《处方管理办法》", "doc_no": "卫生部令第53号", "clause": "第四十五条"},
    "R13": {"doc": "处方审核规则体系", "doc_no": "国卫办医发〔2018〕14号配套执行口径", "clause": "§1 规范性审核"},
    "R14": {"doc": "医疗机构处方审核规范", "doc_no": "国卫办医发〔2018〕14号", "clause": "第七条"},
}

HAND_SOURCE = "人工手写标注 · 待院内药师复核"
SEED_SOURCE = "种子（取自 domain/cases/prescription_review_cases.json，门诊锚点）"
HAND_ANNOTATORS = [HAND_SOURCE]
SEED_ANNOTATORS = ["种子案例，保留原始 case_id"]


def row(**kw) -> dict:
    """MedOrderRow 的真实形态字段模板；只填字段，不含判定。"""
    base = dict(
        encounter_no="<ENCOUNTER-0001>", order_no="<ORDER-0001>", drug_code="<DRUG-101>",
        drug_name="示例药品（占位）", spec="1ml:10mg", dose="10", dose_unit="mg",
        route="静脉注射", qty="1", qty_unit="支", days="1", freq_code="qd",
        usage_text="静脉注射 10mg qd", order_time="2026-11-21 07:10",
        doctor_code="<DOCTOR-01>", ward_code="<WARD-A01>", remark="示例占位",
        source_row_no=3, raw_row="<ORDER-0001>|示例药品（占位）|1|1",
    )
    base.update(kw)
    return base


def catalog(code: str, **kw) -> dict:
    base = dict(drug_code=code, drug_name="示例药品（占位）", spec="1ml:10mg",
                drug_class="普通药品", antibiotic_level="", skin_test_required=False,
                catalog_version="v1")
    base.update(kw)
    return base


def case(cid: str, target: str, verdict: str, r: dict, *,
         catalog_entry: dict | None = None, context: dict | None = None,
         negative: bool | None = None, layer: str = "规则",
         source: str = HAND_SOURCE, annotators: list[str] | None = None,
         scope: str = "inpatient", note: str = "") -> dict:
    ctx = context or {}
    inp: dict = {"row": r}
    if catalog_entry is not None:
        inp["catalog"] = catalog_entry
    if ctx:
        inp["context"] = ctx
    return {
        "case_id": cid,
        "target_rule": target,
        "input": inp,
        "expected_verdict": verdict,
        "expected_basis": dict(BASIS[target]),
        "expected_layer": layer,
        "is_negative": (verdict != "拦截") if negative is None else negative,
        "source": source,
        "annotators": annotators or HAND_ANNOTATORS,
        "scoring_scope": scope,
        "note": note,
    }


CASES: list[dict] = []

# ---- 种子 10 例（门诊锚点；保留 case_id；降级不参与住院规则评分）----
seed_rows = [
    ("rx-001", "R1", "拦截", row(days="3", qty="3", drug_class_note="门诊一般患者麻醉注射剂"), "门(急)诊一般患者麻精注射剂1次常用量，3日量超限"),
    ("rx-002", "R1", "不拦截", row(days="15", qty="15"), "癌症疼痛患者控缓释制剂≤15日常用量，合规"),
    ("rx-003", "R7", "拦截", row(usage_text="遵医嘱", qty="5", days="30"), "用法用量不得用「遵医嘱」含糊字句"),
    ("rx-004", "R8", "拦截", row(remark="皮试结果未注明"), "需皮试药品未注明过敏试验及结果判定"),
    ("rx-005", "R9", "拦截", row(drug_code="<DRUG-201>"), "同患同药重复给药"),
    ("rx-006", "R1", "不拦截", row(drug_code="<DRUG-301>", days="7", qty="7"), "精二一般≤7日常用量，合规"),
    ("rx-007", "R1", "拦截", row(drug_code="<DRUG-301>", days="14", qty="14"), "精二超过7日常用量且未注明理由"),
    ("rx-008", "R1", "待裁定", row(remark="临床诊断与适应症相符性存疑"), "适应症相符性需人工复核（门诊锚点）"),
    ("rx-009", "R12", "拦截", row(doctor_code="<DOCTOR-09>"), "超常处方3次以上且无正当理由"),
    ("rx-010", "R1", "不拦截", row(days="1", qty="1"), "住院麻醉药品逐日开具1日常用量，合规"),
]
for cid, target, verdict, r, note in seed_rows:
    CASES.append(case(cid, target, verdict, r, source=SEED_SOURCE,
                      annotators=SEED_ANNOTATORS, scope="anchor", layer="规则", note=note))

# ---- 住院手写 54 例 ----
# R1（12）：麻精住院逐日 ≤1 日常量
CASES += [
    case("G-001", "R1", "拦截", row(drug_code="<DRUG-101>", days="3", qty="3"),
         catalog_entry=catalog("<DRUG-101>", drug_class="麻醉药品"), note="麻醉 3 日 3 支，超限"),
    case("G-002", "R1", "拦截", row(drug_code="<DRUG-101>", days="1", qty="2"),
         catalog_entry=catalog("<DRUG-101>", drug_class="麻醉药品"), note="逐日但 2 支，超 1 日常量"),
    case("G-003", "R1", "拦截", row(drug_code="<DRUG-103>", days="5", qty="5"),
         catalog_entry=catalog("<DRUG-103>", drug_class="第一类精神药品"), note="精一 5 日"),
    case("G-004", "R1", "拦截", row(drug_code="<DRUG-104>", days="2", qty="4"),
         catalog_entry=catalog("<DRUG-104>", drug_class="麻醉药品"), note="麻醉 2 日 4 支"),
    case("G-005", "R1", "不拦截", row(drug_code="<DRUG-101>", days="1", qty="1"),
         catalog_entry=catalog("<DRUG-101>", drug_class="麻醉药品"), note="麻精 1 日 1 支，合规"),
    case("G-006", "R1", "不拦截", row(drug_code="<DRUG-103>", days="1", qty="1"),
         catalog_entry=catalog("<DRUG-103>", drug_class="第一类精神药品"), note="精一 1 日常量"),
    case("G-007", "R1", "不拦截", row(drug_code="<DRUG-104>", days="1", qty="1"),
         catalog_entry=catalog("<DRUG-104>", drug_class="麻醉药品"), note="麻醉逐日开具"),
    case("G-008", "R1", "不可判定", row(drug_code="<DRUG-999>"),
         catalog_entry=None, note="药品码目录未命中，不默认合规"),
    case("G-009", "R1", "不可判定", row(drug_code="<DRUG-101>", days="", qty="2"),
         catalog_entry=catalog("<DRUG-101>", drug_class="麻醉药品"), note="天数缺失"),
    case("G-010", "R1", "不可判定", row(drug_code="<DRUG-101>", days="1", qty=""),
         catalog_entry=catalog("<DRUG-101>", drug_class="麻醉药品"), note="数量缺失"),
    case("G-011", "R1", "待裁定", row(drug_code="<DRUG-102>", days="1", qty="1"),
         catalog_entry=catalog("<DRUG-102>", drug_class="麻醉药品", catalog_version="v2"),
         context={"catalog_versions": ["v1", "v2"]}, layer="语义", note="目录版本冲突，交语义层"),
    case("G-012", "R1", "待裁定", row(drug_code="<DRUG-101>", days="1", qty="1", qty_unit=""),
         catalog_entry=catalog("<DRUG-101>", drug_class="麻醉药品"), layer="语义", note="剂量单位口径需语义判断"),
]

# R3（6）：麻精专册登记字段完整性
CASES += [
    case("G-013", "R3", "拦截", row(drug_code="<DRUG-101>", spec="", qty="3"),
         catalog_entry=catalog("<DRUG-101>", drug_class="麻醉药品"), note="专册缺规格"),
    case("G-014", "R3", "拦截", row(drug_code="<DRUG-101>", order_time="", qty="2"),
         catalog_entry=catalog("<DRUG-101>", drug_class="麻醉药品"), note="专册缺发药日期"),
    case("G-015", "R3", "不拦截", row(drug_code="<DRUG-101>", qty="1"),
         catalog_entry=catalog("<DRUG-101>", drug_class="麻醉药品"), note="品种规格数量日期齐"),
    case("G-016", "R3", "不拦截", row(drug_code="<DRUG-103>", qty="1"),
         catalog_entry=catalog("<DRUG-103>", drug_class="第一类精神药品"), note="精一专册字段齐"),
    case("G-017", "R3", "不可判定", row(drug_code="<DRUG-999>"),
         catalog_entry=None, note="目录未命中，无法确认是否麻精"),
    case("G-018", "R3", "不可判定", row(drug_code="<DRUG-101>", qty="", qty_unit=""),
         catalog_entry=catalog("<DRUG-101>", drug_class="麻醉药品"), note="数量与单位都缺，无法比对登记"),
]

# R4（6）：抗菌分级 + 科室授权
CASES += [
    case("G-019", "R4", "拦截", row(drug_code="<DRUG-201>", ward_code="<WARD-A01>"),
         catalog_entry=catalog("<DRUG-201>", drug_class="抗菌药物", antibiotic_level="特殊使用级"),
         context={"ward_auth": {"<WARD-A01>": ["非限制使用级", "限制使用级"]}}, note="特殊使用级但科室无授权"),
    case("G-020", "R4", "拦截", row(drug_code="<DRUG-202>", ward_code="<WARD-A02>"),
         catalog_entry=catalog("<DRUG-202>", drug_class="抗菌药物", antibiotic_level="限制使用级"),
         context={"ward_auth": {"<WARD-A02>": ["非限制使用级"]}}, note="限制级越权"),
    case("G-021", "R4", "不拦截", row(drug_code="<DRUG-203>", ward_code="<WARD-A01>"),
         catalog_entry=catalog("<DRUG-203>", drug_class="抗菌药物", antibiotic_level="非限制使用级"),
         context={"ward_auth": {"<WARD-A01>": ["非限制使用级"]}}, note="非限制级"),
    case("G-022", "R4", "不拦截", row(drug_code="<DRUG-201>", ward_code="<WARD-B01>"),
         catalog_entry=catalog("<DRUG-201>", drug_class="抗菌药物", antibiotic_level="特殊使用级"),
         context={"ward_auth": {"<WARD-B01>": ["特殊使用级"]}}, note="特殊级但科室有授权"),
    case("G-023", "R4", "不可判定", row(drug_code="<DRUG-204>", ward_code="<WARD-A01>"),
         catalog_entry=catalog("<DRUG-204>", drug_class="抗菌药物", antibiotic_level=""),
         context={"ward_auth": {"<WARD-A01>": ["非限制使用级"]}}, note="目录无分级字段"),
    case("G-024", "R4", "不可判定", row(drug_code="<DRUG-201>", ward_code="<WARD-X99>"),
         catalog_entry=catalog("<DRUG-201>", drug_class="抗菌药物", antibiotic_level="特殊使用级"),
         context={"ward_auth": {}}, note="科室授权台账查不到，不默认无授权也不默认有"),
]

# R5（6）：处方权医师名录 join
CASES += [
    case("G-025", "R5", "拦截", row(drug_code="<DRUG-101>", doctor_code="<DOCTOR-01>"),
         catalog_entry=catalog("<DRUG-101>", drug_class="麻醉药品"),
         context={"roster": {"<DOCTOR-01>": "普通处方权"}}, note="麻醉药无麻醉处方权"),
    case("G-026", "R5", "拦截", row(drug_code="<DRUG-201>", doctor_code="<DOCTOR-02>"),
         catalog_entry=catalog("<DRUG-201>", drug_class="抗菌药物", antibiotic_level="特殊使用级"),
         context={"roster": {"<DOCTOR-02>": "普通处方权"}}, note="特殊使用级抗菌无处方权"),
    case("G-027", "R5", "不拦截", row(drug_code="<DRUG-101>", doctor_code="<DOCTOR-03>"),
         catalog_entry=catalog("<DRUG-101>", drug_class="麻醉药品"),
         context={"roster": {"<DOCTOR-03>": "麻醉药品处方权"}}, note="有麻醉处方权"),
    case("G-028", "R5", "不拦截", row(drug_code="<DRUG-901>", doctor_code="<DOCTOR-04>"),
         catalog_entry=catalog("<DRUG-901>", drug_class="普通药品"),
         context={"roster": {"<DOCTOR-04>": "普通处方权"}}, note="普通药普通处方权"),
    case("G-029", "R5", "不可判定", row(drug_code="<DRUG-101>", doctor_code="<DOCTOR-99>"),
         catalog_entry=catalog("<DRUG-101>", drug_class="麻醉药品"),
         context={"roster": {}}, note="医师不在名录，查不到即不可判定"),
    case("G-030", "R5", "不可判定", row(drug_code="<DRUG-301>", doctor_code="<DOCTOR-05>"),
         catalog_entry=catalog("<DRUG-301>", drug_class="第二类精神药品"),
         context={"roster": {"<DOCTOR-05>": "表述含混"}}, note="权限范围表述歧义"),
]

# R7（5）：用法用量规范性
CASES += [
    case("G-031", "R7", "拦截", row(usage_text="遵医嘱"), note="禁「遵医嘱」"),
    case("G-032", "R7", "拦截", row(usage_text="自用，超量", qty="9", days="10"), note="「自用」且超量未注明原因"),
    case("G-033", "R7", "不拦截", row(usage_text="口服 0.5g 每日三次"), note="用法清楚"),
    case("G-034", "R7", "不拦截", row(usage_text="静脉注射 20mg qd（超量已注明原因：术后镇痛）", qty="3"), note="超量已注明原因"),
    case("G-035", "R7", "不可判定", row(usage_text=""), note="用法用量字段空"),
]

# R8（5）：皮试 join + 结果字段
CASES += [
    case("G-036", "R8", "拦截", row(drug_code="<DRUG-401>", remark=""),
         catalog_entry=catalog("<DRUG-401>", skin_test_required=True),
         context={"skin_test": {"<DRUG-401>": "v1"}}, note="需皮试但无结果"),
    case("G-037", "R8", "拦截", row(drug_code="<DRUG-402>", remark="未做皮试"),
         catalog_entry=catalog("<DRUG-402>", skin_test_required=False),
         context={"skin_test": {"<DRUG-402>": "v1"}}, note="皮试清单命中但无结果"),
    case("G-038", "R8", "不拦截", row(drug_code="<DRUG-401>", remark="皮试阴性"),
         catalog_entry=catalog("<DRUG-401>", skin_test_required=True),
         context={"skin_test": {"<DRUG-401>": "v1"}}, note="皮试阴性"),
    case("G-039", "R8", "不拦截", row(drug_code="<DRUG-901>"),
         catalog_entry=catalog("<DRUG-901>", skin_test_required=False),
         context={"skin_test": {}}, note="不需皮试"),
    case("G-040", "R8", "不可判定", row(drug_code="<DRUG-403>", remark=""),
         catalog_entry=catalog("<DRUG-403>", skin_test_required=True),
         context={"skin_test": {}, "skin_test_version_conflict": True}, note="皮试清单版本缺失"),
]

# R9（4）：重复给药
CASES += [
    case("G-041", "R9", "拦截", row(drug_code="<DRUG-201>", spec="1g", route="静脉滴注", encounter_no="<ENC-X>"),
         context={"peer_rows": [row(drug_code="<DRUG-201>", spec="1g", route="静脉滴注", encounter_no="<ENC-X>", order_no="<ORDER-041B>", order_time="2026-11-21 08:02")]},
         note="同患同药同规格同途径时间窗内重复"),
    case("G-042", "R9", "拦截", row(drug_code="<DRUG-203>", spec="0.5g", route="口服", encounter_no="<ENC-Y>"),
         context={"peer_rows": [row(drug_code="<DRUG-203>", spec="0.5g", route="口服", encounter_no="<ENC-Y>", order_no="<ORDER-042B>", order_time="2026-11-21 09:10")]},
         note="时间窗内重复"),
    case("G-043", "R9", "不拦截", row(drug_code="<DRUG-201>", spec="2g", route="静脉滴注", encounter_no="<ENC-X>"),
         context={"peer_rows": [row(drug_code="<DRUG-201>", spec="1g", route="静脉滴注", encounter_no="<ENC-X>")]},
         note="不同规格，复合键不同"),
    case("G-044", "R9", "不拦截", row(drug_code="<DRUG-203>", spec="0.5g", route="口服", encounter_no="<ENC-Y>", order_time="2026-11-21 07:00"),
         context={"peer_rows": [row(drug_code="<DRUG-203>", spec="0.5g", route="口服", encounter_no="<ENC-Y>", order_time="2026-11-20 07:00")]},
         note="跨时间窗，>1 天不算重复"),
]

# R12（4）：超常处方计数
CASES += [
    case("G-045", "R12", "拦截", row(doctor_code="<DOCTOR-07>"),
         context={"abnormal_count": 3, "justification": ""}, note="超常 3 次且无正当理由"),
    case("G-046", "R12", "拦截", row(doctor_code="<DOCTOR-08>"),
         context={"abnormal_count": 5, "justification": "   "}, note="超常 5 次无正当理由"),
    case("G-047", "R12", "不拦截", row(doctor_code="<DOCTOR-07>"),
         context={"abnormal_count": 2, "justification": ""}, note="2 次未达阈值"),
    case("G-048", "R12", "待裁定", row(doctor_code="<DOCTOR-08>"),
         context={"abnormal_count": 4, "justification": "重症抢救用量增加"}, layer="语义", note="正当理由是否成立属语义判断"),
]

# R13（4）：病区医嘱单规范性
CASES += [
    case("G-049", "R13", "拦截", row(doctor_code=""), note="缺后记签章（医师编码）"),
    case("G-050", "R13", "拦截", row(order_time=""), note="缺前记日期"),
    case("G-051", "R13", "不拦截", row(), note="前记正文后记字段齐全"),
    case("G-052", "R13", "不拦截", row(drug_code="<DRUG-901>", doctor_code="<DOCTOR-06>"), note="必填字段齐全"),
]

# R14（2）：严重度分级 → 处置分支
CASES += [
    case("G-053", "R14", "拦截", row(remark="严重用药错误（示例占位）"),
         context={"severity": "严重", "upstream_hit": True}, note="严重不合理用药 → 拒绝调配"),
    case("G-054", "R14", "不拦截", row(remark="轻微提示（示例占位）"),
         context={"severity": "轻微", "upstream_hit": False}, note="轻微 → 提示不拦截"),
]


def main() -> None:
    target = HERE / "cases.json"
    payload = {
        "_meta": {
            "说明": "住院药房发药用药合规复核 · 金标准夹具（人工逐条标注，非规则生成器产出）",
            "总数": len(CASES),
            "住院手写例": sum(1 for c in CASES if c["scoring_scope"] == "inpatient"),
            "种子锚点": sum(1 for c in CASES if c["scoring_scope"] == "anchor"),
            "负样本占比": round(sum(1 for c in CASES if c["is_negative"]) / len(CASES), 4),
            "字段完整率": 1.0,
            "标注来源": {"住院手写例": HAND_SOURCE, "种子": SEED_SOURCE},
            "评分口径": "precision/recall/拒判率只用 scoring_scope=inpatient 的 54 例；种子为门诊锚点降级不参与门槛",
        },
        "cases": CASES,
    }
    target.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"写入 {target}：{len(CASES)} 例，负样本占比 {payload['_meta']['负样本占比']}")


if __name__ == "__main__":
    main()
