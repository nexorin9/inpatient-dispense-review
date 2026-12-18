"""T8 量限 / 边界规则测试：R1 R3 R7 R9 R12 R14，阈值两侧、空值、跨零点逐条断言。"""

from __future__ import annotations

from inp_review.models import MedOrderRow, VerdictKind
from inp_review.rules.limit_rules import (
    check_r1, check_r3, check_r7, check_r9, check_r12, check_r14,
)

NARCOTIC = {"drug_code": "D1", "drug_class": "麻醉药品", "spec": "1ml:10mg", "catalog_version": "v1"}


def row(**kw):
    base = dict(encounter_no="<E>", order_no="<O>", drug_code="D1", drug_name="示例药",
                spec="1ml:10mg", qty="1", qty_unit="支", days="1", usage_text="静注 10mg qd",
                order_time="2026-11-21 07:10", remark="")
    base.update(kw)
    return MedOrderRow(**base)


def test_r1_threshold_both_sides_and_missing():
    assert check_r1(row(days="1", qty="1"), NARCOTIC).kind is VerdictKind.CLEAR
    assert check_r1(row(days="2", qty="1"), NARCOTIC).kind is VerdictKind.HIT
    assert check_r1(row(days="1", qty="2"), NARCOTIC).kind is VerdictKind.HIT
    assert check_r1(row(days="", qty="2"), NARCOTIC).kind is VerdictKind.UNDECIDABLE
    assert check_r1(row(days="1", qty=""), NARCOTIC).kind is VerdictKind.UNDECIDABLE
    # 目录未命中 → 不可判定（下方空 dict 表示目录里没有该药）
    assert check_r1(row(drug_code="NOPE"), {}).kind is VerdictKind.UNDECIDABLE


def test_r1_fullwidth_numbers():
    # 全角数字已在 adapter 层归一；规则层也容忍全角（防御性）
    assert check_r1(row(days="２", qty="２"), NARCOTIC).kind is VerdictKind.HIT


def test_r3_registry_boundary():
    assert check_r3(row(spec="1ml:10mg", qty="1", order_time="2026-11-21 07:10"), NARCOTIC).kind is VerdictKind.CLEAR
    assert check_r3(row(spec="", qty="1"), NARCOTIC).kind is VerdictKind.HIT
    assert check_r3(row(spec="1ml", qty="", qty_unit=""), NARCOTIC).kind is VerdictKind.UNDECIDABLE
    assert check_r3(row(drug_code="NOPE"), None).kind is VerdictKind.UNDECIDABLE


def test_r7_vague_and_overdose_with_reason():
    assert check_r7(row(usage_text="遵医嘱")).kind is VerdictKind.HIT
    assert check_r7(row(usage_text="自用")).kind is VerdictKind.HIT
    assert check_r7(row(usage_text=""), ) .kind is VerdictKind.UNDECIDABLE
    assert check_r7(row(qty="9", days="10", usage_text="静注 9mg")).kind is VerdictKind.HIT
    assert check_r7(row(qty="9", days="10", usage_text="静注 9mg（已注明原因：术后镇痛）")).kind is VerdictKind.CLEAR
    assert check_r7(row(usage_text="静注 10mg qd")).kind is VerdictKind.CLEAR


def test_r9_duplicate_key_and_cross_midnight():
    peer = row(order_no="<O2>", encounter_no="<E>", drug_code="D1", spec="1ml:10mg", route="", order_time="2026-11-21 23:50")
    current = row(order_time="2026-11-22 00:10")
    # 跨零点：当前 row 的 route 默认空，peer route 空 → 同键，20 分钟间隔 → 命中
    assert check_r9(current, context={"peer_rows": [peer], "window_hours": 24}).kind is VerdictKind.HIT
    # 不同规格 → 不命中
    other_spec = row(order_no="<O3>", spec="2ml:20mg", order_time="2026-11-21 23:55")
    assert check_r9(current, context={"peer_rows": [other_spec]}).kind is VerdictKind.CLEAR
    # 缺开立时间 → 不可判定
    assert check_r9(row(order_time=""), context={"peer_rows": [peer]}).kind is VerdictKind.UNDECIDABLE


def test_r12_sliding_window_and_justification():
    assert check_r12(row(), context={"abnormal_count": 2}).kind is VerdictKind.CLEAR
    assert check_r12(row(), context={"abnormal_count": 3, "justification": ""}).kind is VerdictKind.HIT
    assert check_r12(row(), context={"abnormal_count": 5, "justification": "   "}).kind is VerdictKind.HIT
    # 有正当理由文本 → 规则层不下结论，交语义层（待裁定）
    assert check_r12(row(), context={"abnormal_count": 4, "justification": "重症抢救"}) is None


def test_r14_severity_branch():
    assert check_r14(row(), context={"severity": "严重", "upstream_hit": True}).kind is VerdictKind.HIT
    assert check_r14(row(), context={"severity": "轻微", "upstream_hit": False}).kind is VerdictKind.CLEAR
    assert "待药事会确认" in check_r14(row(), context={"severity": "轻微"}).reason


def test_same_order_no_different_encounter_fails_loudly(tmp_path):
    """实体绑定三键：同医嘱号不同住院号 → 整批失败（adapter 层守住）。"""
    from inp_review.adapters.base import AdapterError, ErrorCode
    from inp_review.adapters.file_drop import load_orders
    from openpyxl import Workbook

    path = tmp_path / "dup.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.append(["住院号", "医嘱号", "药品编码", "药品名称", "数量", "天数"])
    ws.append(["<E1>", "<O1>", "D1", "示例", "1", "1"])
    ws.append(["<E2>", "<O1>", "D1", "示例", "1", "1"])
    wb.save(path)
    try:
        load_orders(path)
    except AdapterError as exc:
        assert exc.code is ErrorCode.ENTITY_BINDING
    else:
        raise AssertionError("同医嘱号不同住院号应显式报错")
