"""竖切主路径的回归测试：分派 → 门控 → R1 判定 → 落产物。

用真实形态样例（合并表头、重复表头、空行、全角数字、缺列），
断言「命中 / 不拦截 / 不可判定 / 跳过」四条路径各自可复现。
"""

from __future__ import annotations

import csv
from pathlib import Path

import pytest

from inp_review.adapters.base import AdapterError, ErrorCode
from inp_review.adapters.file_drop import load_drug_catalog, load_orders
from inp_review.config import Settings
from inp_review.dispatch.density import estimate_density
from inp_review.dispatch.gate import apply_gate
from inp_review.dispatch.router import dispatch_rows
from inp_review.models import MedOrderRow, RowForm, VerdictKind
from inp_review.review.engine import run_slice
from inp_review.rules.limit_rules import check_r1

SAMPLES = Path(__file__).parent / "samples"
ORDERS = SAMPLES / "当批提药单样例.xlsx"
CATALOG = SAMPLES / "院内药品目录.xlsx"


@pytest.fixture()
def catalog():
    return load_drug_catalog(CATALOG)


def test_reads_real_shaped_orders():
    rows = load_orders(ORDERS)
    assert rows, "提药单应至少读出一行"
    # 合并表头被跳过：首行数据应是药品行，不是表头
    assert rows[0].order_no == "<ORDER-0001>"
    # 全角数字已归一
    full_width = [r for r in rows if r.order_no == "<ORDER-0005>"]
    assert full_width and full_width[0].qty == "2" and full_width[0].days == "2"
    # 生僻字不丢字
    rare = [r for r in rows if r.order_no == "<ORDER-0007>"]
    assert rare and "䶮" in rare[0].remark
    # 超长备注留截断痕迹
    long_remark = [r for r in rows if r.order_no == "<ORDER-0008>"]
    assert long_remark and any("备注截断" in n for n in long_remark[0].notes)


def test_dispatch_covers_every_row():
    rows = load_orders(ORDERS)
    entries = dispatch_rows(rows)
    assert len(entries) == len(rows)
    forms = {e.form for e in entries}
    assert RowForm.DRUG_ORDER in forms
    assert RowForm.REMARK_PROSE in forms


def test_gate_skips_low_density_empty_and_repeat_header():
    rows = load_orders(ORDERS)
    entries = dispatch_rows(rows)
    result = apply_gate(entries, Settings().density_threshold)
    reasons = [s.reason for s in result.skipped]
    assert len(result.kept) + len(result.skipped) == len(rows)
    assert any("判定信息密度" in r for r in reasons)
    assert any(r == "空行" for r in reasons)
    assert any(r == "重复表头行" for r in reasons)
    # 跳过的行不得进判定
    skipped_rows = {s.source_row_no for s in result.skipped}
    for entry in result.kept:
        assert entry.row.source_row_no not in skipped_rows


def test_density_of_empty_row_is_zero():
    assert estimate_density(MedOrderRow(raw_row="")).score == 0.0


def test_r1_hit_clear_and_undecidable(catalog):
    rows = {r.order_no: r for r in load_orders(ORDERS)}

    hit = check_r1(rows["<ORDER-0001>"], catalog)
    assert hit is not None and hit.kind is VerdictKind.HIT
    assert hit.basis.doc_no == "卫生部令第53号"
    assert hit.basis.clause == "第二十五条"
    assert hit.basis.quote
    assert hit.extra_basis is not None and hit.extra_basis.clause.startswith("§3")

    clear = check_r1(rows["<ORDER-0002>"], catalog)
    assert clear is not None and clear.kind is VerdictKind.CLEAR

    missing_catalog = check_r1(rows["<ORDER-0004>"], catalog)
    assert missing_catalog is not None and missing_catalog.kind is VerdictKind.UNDECIDABLE

    missing_days = check_r1(rows["<ORDER-0006>"], catalog)
    assert missing_days is not None and missing_days.kind is VerdictKind.UNDECIDABLE

    ordinary = check_r1(rows["<ORDER-0003>"], catalog)
    assert ordinary is None


def test_duplicate_order_no_across_encounters_fails_loudly(tmp_path):
    """同医嘱号不同住院号 → 整批实体绑定失败，显式报错，不静默跳过。"""

    from openpyxl import Workbook

    path = tmp_path / "dup.xlsx"
    wb = Workbook()
    ws = wb.active
    ws.append(["住院号", "医嘱号", "药品编码", "药品名称", "数量", "天数"])
    ws.append(["<ENCOUNTER-0001>", "<ORDER-0001>", "<DRUG-101>", "盐酸哌替啶注射液", "3", "3"])
    ws.append(["<ENCOUNTER-0002>", "<ORDER-0001>", "<DRUG-101>", "盐酸哌替啶注射液", "3", "3"])
    wb.save(path)

    with pytest.raises(AdapterError) as excinfo:
        load_orders(path)
    assert excinfo.value.code is ErrorCode.ENTITY_BINDING


def test_slice_writes_verdicts_with_row_anchor(tmp_path):
    out = tmp_path / "verdicts.csv"
    summary, verdicts = run_slice(ORDERS, out, catalog_path=CATALOG)

    assert out.exists()
    with out.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) >= 1
    for row in rows:
        assert row["医嘱号"]
        assert row["规则编号"] == "R1"
        assert row["条款"]
        assert row["依据短引"]
        assert row["源行号"].isdigit()
        assert row["原始医嘱行"]
        assert row["判定"] in ("命中", "不可判定")
    assert summary.hit_count >= 1
    assert summary.undecidable_count >= 1
    assert summary.gated_out_rows >= 1
