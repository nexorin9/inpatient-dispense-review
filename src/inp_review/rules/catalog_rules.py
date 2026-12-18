"""规则内核 v1：目录 join 类判定（R4 分级授权 · R5 处方权 · R8 皮试 · R13 医嘱单规范性）。

查不到即「不可判定」——药品码命中 0/多、找不到该医师、目录版本冲突 → 该条判不可判定
并进待药师裁定，不猜、不当合规。这是本产品与「查不到就放行」的关键差别。

所有 check_rN 统一签名：check_rN(row, entry, context) -> Verdict | None
- entry: 单个 DrugCatalog 条目（dict 或 dataclass）或 None（目录未命中），
  也兼容生产路径的 dict[str, DrugCatalog]（按 row.drug_code 取）。
- context: 心数据上下文（ward_auth / roster / skin_test 等）。
"""

from __future__ import annotations

from ..models import Basis, DrugCatalog, Layer, MedOrderRow, Verdict, VerdictKind
from .pack import Rule

R_BASIS: dict[str, Basis] = {
    "R4": Basis("医疗质量安全核心制度要点", "国卫医发〔2018〕8号", "十六、抗菌药物分级管理制度",
                "抗菌药物分为非限制使用级、限制使用级与特殊使用级三级。"),
    "R5": Basis("医疗机构处方审核规范", "国卫办医发〔2018〕14号", "第三条（三）",
                "审核处方医师是否根据《处方管理办法》在执业地点取得相应的处方权。"),
    "R8": Basis("处方审核规则体系", "国卫办医发〔2018〕14号配套执行口径", "§1 适宜性审核第1项",
                "规定必须做皮试的药品，处方医师是否注明过敏试验及结果的判定。"),
    "R13": Basis("处方审核规则体系", "国卫办医发〔2018〕14号配套执行口径", "§1 规范性审核",
                 "前记、正文、后记必填字段应当齐全。"),
}

ANTIBIOTIC_LEVELS = ("非限制使用级", "限制使用级", "特殊使用级")
SPECIAL_CLASSES = ("麻醉药品", "第一类精神药品", "第二类精神药品", "医疗用毒性药品", "放射性药品", "抗菌药物")


def _entry_of(row: MedOrderRow, catalog) -> DrugCatalog | dict | None:
    # 空 dict 表示目录里查不到该药，归为 None（不可判定，不默认合规）
    if not catalog:
        return None
    if isinstance(catalog, dict):
        if all(isinstance(v, DrugCatalog) for v in catalog.values()):
            return catalog.get(row.drug_code)
        if "drug_code" in catalog:
            return catalog  # 单个条目 dict
        return catalog.get(row.drug_code)  # 普通 {code: entry} dict
    return catalog


def _v(entry, name: str, default=""):
    if entry is None:
        return default
    if isinstance(entry, dict):
        return entry.get(name, default)
    return getattr(entry, name, default)


def _verdict(rule_id: str, row: MedOrderRow, kind: VerdictKind, reason: str) -> Verdict:
    basis = R_BASIS[rule_id]
    return Verdict(
        rule_id=rule_id, rule_name=f"{rule_id} {basis.clause}", kind=kind,
        layer=Layer.RULE, basis=basis, row=row, reason=reason,
    )


def _undecidable(rule_id: str, row: MedOrderRow, reason: str) -> Verdict:
    return _verdict(rule_id, row, VerdictKind.UNDECIDABLE, reason)


def check_r4(row: MedOrderRow, catalog, context: dict) -> Verdict | None:
    """R4：抗菌三级分级 + 科室授权名录 join；查不到即不可判定。"""

    entry = _entry_of(row, catalog)
    level = str(_v(entry, "antibiotic_level", "") or "")
    dclass = str(_v(entry, "drug_class", "") or "")
    if level not in ANTIBIOTIC_LEVELS:
        if dclass == "抗菌药物" and not level:
            return _undecidable("R4", row, "药品目录无抗菌分级字段，无法与科室授权比对，不默认合规")
        return None  # 非抗菌药，R4 不适用
    ward_auth = context.get("ward_auth", {}) or {}
    if row.ward_code not in ward_auth:
        return _undecidable("R4", row, f"病区 {row.ward_code or '（空）'} 在抗菌药物授权台账查不到，不默认有授权也不默认无")
    allowed = ward_auth[row.ward_code]
    if level in allowed:
        return _verdict("R4", row, VerdictKind.CLEAR, f"{level}在病区 {row.ward_code} 授权范围内")
    return _verdict("R4", row, VerdictKind.HIT,
                    f"药品分级为{level}，病区 {row.ward_code} 授权仅 {allowed}，越级使用")


def check_r5(row: MedOrderRow, catalog, context: dict) -> Verdict | None:
    """R5：麻精毒放射抗菌须由有相应处方权医师开具；医师查不到即不可判定。"""

    entry = _entry_of(row, catalog)
    dclass = str(_v(entry, "drug_class", "") or "")
    if dclass not in SPECIAL_CLASSES:
        return _verdict("R5", row, VerdictKind.CLEAR, f"药品类别「{dclass or '普通药品'}」不属需专门处方权类别")
    roster = context.get("roster", {}) or {}
    scope = roster.get(row.doctor_code)
    if scope is None:
        return _undecidable("R5", row, f"医师 {row.doctor_code or '（空）'} 不在处方权名录，不可默认有权限")
    if "表述含混" in str(scope):
        return _undecidable("R5", row, f"医师 {row.doctor_code} 处方权范围「{scope}」口径歧义，需药师裁定")
    text = str(scope)
    if dclass == "抗菌药物":
        ok = "抗菌" in text
    elif dclass == "麻醉药品":
        ok = "麻醉" in text
    elif "精神药品" in dclass:
        ok = "精神" in text
    else:
        ok = dclass[:2] in text
    if ok:
        return _verdict("R5", row, VerdictKind.CLEAR, f"医师 {row.doctor_code} 处方权「{scope}」覆盖{dclass}")
    return _verdict("R5", row, VerdictKind.HIT,
                    f"{dclass}须有相应处方权，医师 {row.doctor_code} 仅「{scope}」，权限不符")


def check_r8(row: MedOrderRow, catalog, context: dict) -> Verdict | None:
    """R8：须皮试药品注明过敏试验及结果判定；清单版本冲突即不可判定。"""

    entry = _entry_of(row, catalog)
    skin_test = context.get("skin_test", {}) or {}
    if context.get("skin_test_version_conflict"):
        return _undecidable("R8", row, "皮试清单版本冲突，无法确认是否须皮试，不默认合规")
    required = bool(_v(entry, "skin_test_required", False)) or row.drug_code in skin_test
    if not required:
        return _verdict("R8", row, VerdictKind.CLEAR, "药品不在皮试清单，无需皮试标注")
    text = f"{row.remark} {row.usage_text}"
    if "阴性" in text or "皮试结果：" in text:
        return _verdict("R8", row, VerdictKind.CLEAR, f"已注明皮试结果：{row.remark or row.usage_text}")
    return _verdict("R8", row, VerdictKind.HIT, "须皮试药品未注明过敏试验及结果判定")


def check_r13(row: MedOrderRow, catalog=None, context: dict | None = None) -> Verdict | None:
    """R13：病区用药医嘱单前记/正文/后记必填字段存在性。"""

    required = {
        "order_no": "医嘱号（前记）",
        "order_time": "开立日期（前记）",
        "drug_code": "药品编码（正文）",
        "drug_name": "药品名称（正文）",
        "qty": "数量（正文）",
        "usage_text": "用法用量（正文）",
        "doctor_code": "签章医师（后记）",
    }
    missing = [label for field, label in required.items() if not getattr(row, field, "")]
    if missing:
        return _verdict("R13", row, VerdictKind.HIT, "医嘱单必填字段缺失：" + "、".join(missing))
    return _verdict("R13", row, VerdictKind.CLEAR, "前记/正文/后记必填字段齐全")


CATALOG_CHECKS = {"R4": check_r4, "R5": check_r5, "R8": check_r8, "R13": check_r13}


def for_pack(pack) -> dict[str, object]:
    """返回规则包元数据与可实现算子的对应（供 T9 报告说明哪些规则有实现）。"""

    return {r.id: {"name": r.name, "implemented": r.id in CATALOG_CHECKS} for r in pack.rules}


__all__ = ["R_BASIS", "check_r4", "check_r5", "check_r8", "check_r13", "CATALOG_CHECKS", "Rule"]
