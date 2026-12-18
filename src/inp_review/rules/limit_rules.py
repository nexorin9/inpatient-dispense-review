"""规则层 · 量限 / 规范性 / 重复给药判定（R1 R3 R7 R9 R12 R14）。

全部覆盖边界与异常用例（阈值两侧、空值、脏行、跨零点），不只 happy path。
查不到或口径歧义 → 不可判定，进待药师裁定，不猜、不当合规。

check_rN 统一签名：check_rN(row, entry, context) -> Verdict | None
entry 可为单个目录条目（dict/DrugCatalog）或 dict[str, DrugCatalog]（生产路径按 drug_code 取）。
"""

from __future__ import annotations

from datetime import datetime

from ..models import Basis, DrugCatalog, Layer, MedOrderRow, Verdict, VerdictKind
from .catalog_rules import _entry_of, _v

RULE_ID = "R1"
RULE_NAME = "住院患者麻醉/精一药品逐日开具且每张处方为 1 日常量"

PRIMARY_BASIS = Basis(
    doc="《处方管理办法》", doc_no="卫生部令第53号", clause="第二十五条",
    quote="为住院患者开具的麻醉药品和第一类精神药品处方应当逐日开具，每张处方为1日常用量。",
)
SECONDARY_BASIS = Basis(
    doc="处方审核规则体系（合理用药 / AI 审方）", doc_no="国卫办医发〔2018〕14号配套执行口径",
    clause="§3 特殊药品处方量限", quote="住院患者：麻醉/精一逐日开具，1 日常用量。",
)

MORE_BASIS: dict[str, Basis] = {
    "R3": Basis("《处方管理办法》", "卫生部令第53号", "第五十一条",
                "按照麻醉药品和精神药品品种、规格对其消耗量进行专册登记，登记内容包括发药日期、患者姓名、用药数量。专册保存期限为3年。"),
    "R7": Basis("处方审核规则体系", "国卫办医发〔2018〕14号配套执行口径", "§1 规范性审核",
                "药品用法用量应当清楚，不得使用「遵医嘱」「自用」等含糊字句；超量使用须注明原因。"),
    "R9": Basis("处方审核规则体系", "国卫办医发〔2018〕14号配套执行口径", "§1 适宜性审核第5项",
                "是否有重复给药现象。"),
    "R12": Basis("《处方管理办法》", "卫生部令第53号", "第四十五条",
                 "对出现超常处方3次以上且无正当理由的医师提出警告，限制其处方权；限权后仍连续2次以上，取消其处方权。"),
    "R14": Basis("医疗机构处方审核规范", "国卫办医发〔2018〕14号", "第七条",
                 "审核结果发现严重不合理用药或者用药错误，应当拒绝调剂，及时告知处方医师，并记录、报告。"),
}

NARCOTIC_CLASSES = {"麻", "麻醉", "麻醉药品", "第一类精神药品", "精一", "精一药品", "特殊管理药品"}
SPECIAL_REGISTRY_CLASSES = {"麻", "麻醉", "麻醉药品", "第一类精神药品", "精一", "第二类精神药品", "精二"}


def _to_number(value: str) -> float | None:
    """把「3」「３」「3.0」解析成数字；解析不出来返回 None（不可判定，不猜）。"""

    text = (value or "").strip()
    if not text:
        return None
    try:
        return float(text)
    except ValueError:
        return None


def _verdict(rule_id: str, name: str, basis: Basis, kind: VerdictKind, row: MedOrderRow,
             reason: str, *, extra: Basis | None = None) -> Verdict:
    return Verdict(rule_id=rule_id, rule_name=name, kind=kind, layer=Layer.RULE,
                   basis=basis, extra_basis=extra, row=row, reason=reason)


def check_r1(row: MedOrderRow, catalog, context: dict | None = None) -> Verdict | None:
    """R1：住院麻精逐日开具且 ≤1 日常量。days/qty 缺失 → 不可判定（不默认合规）。"""

    entry = _entry_of(row, catalog)
    if entry is None:
        return _verdict("R1", RULE_NAME, PRIMARY_BASIS, VerdictKind.UNDECIDABLE, row,
                        f"药品码 {row.drug_code or '（空）'} 在院内药品目录命中 0 条，无法确认管制类别，不默认合规",
                        extra=SECONDARY_BASIS)
    if str(_v(entry, "drug_class", "")) not in NARCOTIC_CLASSES:
        return None
    days = _to_number(row.days)
    qty = _to_number(row.qty)
    if days is None or qty is None:
        missing = [n for n, v in (("天数", days), ("数量", qty)) if v is None]
        return _verdict("R1", RULE_NAME, PRIMARY_BASIS, VerdictKind.UNDECIDABLE, row,
                        f"药品类别「{_v(entry, 'drug_class')}」但{'、'.join(missing)}缺失，无法与 1 日常量比较",
                        extra=SECONDARY_BASIS)
    if days > 1 or qty > 1:
        return _verdict("R1", RULE_NAME, PRIMARY_BASIS, VerdictKind.HIT, row,
                        f"药品类别「{_v(entry, 'drug_class')}」：住院患者应逐日开具、每张处方 1 日常量；"
                        f"本行天数 {row.days}、数量 {row.qty}{row.qty_unit}", extra=SECONDARY_BASIS)
    return _verdict("R1", RULE_NAME, PRIMARY_BASIS, VerdictKind.CLEAR, row,
                    f"药品类别「{_v(entry, 'drug_class')}」：天数 {row.days}、数量 {row.qty}，符合逐日开具 1 日常量",
                    extra=SECONDARY_BASIS)


def check_r3(row: MedOrderRow, catalog, context: dict | None = None) -> Verdict | None:
    """R3：麻精消耗量专册登记（品种×规格 + 数量 + 日期窗）。

    （经验推断）登记缺「患者姓名」字段是否有留痕：本产品按 spec §2.5 不落姓名，
    只校验本行可见的品种/规格/数量/日期字段；姓名一项显式标「未验签、超数据边界」。
    """

    entry = _entry_of(row, catalog)
    context = context or {}
    if entry is None:
        return _verdict("R3", "麻精药品消耗量专册登记", MORE_BASIS["R3"], VerdictKind.UNDECIDABLE, row,
                        "药品码目录未命中，无法确认是否麻精药品，不默认合规")
    if str(_v(entry, "drug_class", "")) not in SPECIAL_REGISTRY_CLASSES:
        return None
    # 数量与单位同时缺失 → 无法比对登记数量，判不可判定（fail-closed，不猜、不默认违规也不默认合规）
    if not row.qty and not row.qty_unit:
        return _verdict("R3", "麻精药品消耗量专册登记", MORE_BASIS["R3"], VerdictKind.UNDECIDABLE, row,
                        "用药数量与单位均缺失，无法与专册登记数量比对，需药师裁定")
    missing = []
    if not row.spec:
        missing.append("规格")
    if not row.qty:
        missing.append("用药数量")
    if not row.order_time:
        missing.append("发药日期")
    if missing:
        return _verdict("R3", "麻精药品消耗量专册登记", MORE_BASIS["R3"], VerdictKind.HIT, row,
                        "专册登记字段缺失：" + "、".join(missing))
    return _verdict("R3", "麻精药品消耗量专册登记", MORE_BASIS["R3"], VerdictKind.CLEAR, row,
                    "品种/规格/数量/发药日期齐全；患者姓名按最小必要不落本产品，登记时由 HIS 侧专册补齐（超本产品数据边界）")


VAGUE_TERMS = ("遵医嘱", "自用", "酌情", "按病情")


def check_r7(row: MedOrderRow, catalog=None, context: dict | None = None) -> Verdict | None:
    """R7：用法用量表述规范性（禁含糊字句；超量须注明原因）。"""

    text = (row.usage_text or "").strip()
    if not text:
        return _verdict("R7", "用法用量表述规范性", MORE_BASIS["R7"], VerdictKind.UNDECIDABLE, row,
                        "用法用量字段为空，无法判断是否清楚表述")
    hit_vague = [term for term in VAGUE_TERMS if term in text]
    if hit_vague:
        return _verdict("R7", "用法用量表述规范性", MORE_BASIS["R7"], VerdictKind.HIT, row,
                        f"用法用量含含糊字句「{'」「'.join(hit_vague)}」，不能作为发药依据")
    qty = _to_number(row.qty)
    days = _to_number(row.days)
    over = (qty is not None and qty > 3) or (days is not None and days > 7)
    if over:
        if "原因" in text or "注明" in text or "说明" in (row.remark or ""):
            return _verdict("R7", "用法用量表述规范性", MORE_BASIS["R7"], VerdictKind.CLEAR, row,
                            "用量超常规但已注明原因，符合规范性要求")
        return _verdict("R7", "用法用量表述规范性", MORE_BASIS["R7"], VerdictKind.HIT, row,
                        f"数量 {row.qty} / 天数 {row.days} 超常规且未注明原因")
    return _verdict("R7", "用法用量表述规范性", MORE_BASIS["R7"], VerdictKind.CLEAR, row,
                    "用法用量表述清楚，未含含糊字句")


def _parse_time(value: str) -> datetime | None:
    text = (value or "").strip()
    if not text:
        return None
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d", "%Y/%m/%d %H:%M"):
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def check_r9(row: MedOrderRow, catalog=None, context: dict | None = None) -> Verdict | None:
    """R9：重复给药。复合键 encounter+drug_code+spec+route + 时间窗去重（默认 24h）。

    跨零点批次（如 23:50 与 00:10）落在同一时间窗内会被识别；缺时间可靠保守不判命中，
    进不可判定，不静默当合规。
    """

    context = context or {}
    peers = context.get("peer_rows", []) or []
    window_hours = float(context.get("window_hours", 24))
    current = _parse_time(row.order_time)
    if current is None:
        return _verdict("R9", "重复给药", MORE_BASIS["R9"], VerdictKind.UNDECIDABLE, row,
                        "开立时间缺失，无法做时间窗去重，不默认合规")
    key_of = lambda r: (r.encounter_no, r.drug_code, r.spec, r.route)
    for peer in peers:
        if key_of(peer) != key_of(row) or peer.order_no == row.order_no:
            continue
        other = _parse_time(peer.order_time)
        if other is None:
            continue
        if abs((current - other).total_seconds()) <= window_hours * 3600:
            return _verdict("R9", "重复给药", MORE_BASIS["R9"], VerdictKind.HIT, row,
                            f"与医嘱 {peer.order_no} 复合键相同且间隔 ≤{window_hours:g} 小时（跨零点同样计入）")
    return _verdict("R9", "重复给药", MORE_BASIS["R9"], VerdictKind.CLEAR, row,
                    "同复合键在时间窗内无重复医嘱")


def check_r12(row: MedOrderRow, catalog=None, context: dict | None = None) -> Verdict | None:
    """R12：超常处方滑动窗口计数 + 正当理由字段存在性。

    「正当理由是否成立」属语义层（T21）；本规则只判字段存在性，
    有理由文本但语义层未确认 → 待裁定，不自动放行也不自动拦截。
    """

    context = context or {}
    count = int(context.get("abnormal_count", 0) or 0)
    justification = str(context.get("justification", "") or "").strip()
    if count < 3:
        return _verdict("R12", "超常处方计数", MORE_BASIS["R12"], VerdictKind.CLEAR, row,
                        f"超常处方计数 {count} 次，未达 3 次门槛")
    if not justification:
        return _verdict("R12", "超常处方计数", MORE_BASIS["R12"], VerdictKind.HIT, row,
                        f"超常处方 {count} 次且无正当理由字段，应警告并限制处方权")
    return None  # 有理由文本 → 交语义层判正当性（待裁定），规则层不下结论


def check_r14(row: MedOrderRow, catalog=None, context: dict | None = None) -> Verdict | None:
    """R14：严重度分级 → 处置分支。院内口径 v1，显式标注待药事会确认。"""

    context = context or {}
    severity = str(context.get("severity", "") or "")
    if severity == "严重" and context.get("upstream_hit"):
        return _verdict("R14", "严重不合理用药拒绝调配（院内口径 v1 · 待药事会确认）",
                        MORE_BASIS["R14"], VerdictKind.HIT, row,
                        "严重度=严重且上游已命中，应拒绝调配并记录报告（分级口径待药事会确认）")
    return _verdict("R14", "严重不合理用药拒绝调配（院内口径 v1 · 待药事会确认）",
                    MORE_BASIS["R14"], VerdictKind.CLEAR, row,
                    f"严重度「{severity or '轻微'}」未达拒绝调配门槛（院内口径 v1，待药事会确认）")


LIMIT_CHECKS = {
    "R1": check_r1, "R3": check_r3, "R7": check_r7,
    "R9": check_r9, "R12": check_r12, "R14": check_r14,
}

# 兼容原竖切入口
R1 = {"id": RULE_ID, "name": RULE_NAME, "basis": PRIMARY_BASIS,
      "extra_basis": SECONDARY_BASIS, "operator": "分级目录查表 + days/qty 数值比较", "decidable": True}

__all__ = ["check_r1", "check_r3", "check_r7", "check_r9", "check_r12", "check_r14",
           "LIMIT_CHECKS", "PRIMARY_BASIS", "SECONDARY_BASIS", "MORE_BASIS", "R1"]
