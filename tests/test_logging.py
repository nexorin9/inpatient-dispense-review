"""T36 结构化日志与批次摘要测试：摘要字段齐全 / 载荷不落日志 / 单步失败继续。"""

from __future__ import annotations

import json

from inp_review.storage.logging import SUMMARY_FIELDS, StructuredLogger


def test_summary_fields_complete(tmp_path):
    logger = StructuredLogger("B1")
    logger.summary.input_rows = 10
    logger.summary.gated_out_rows = 3
    result = logger.finish(summary_path=tmp_path / "summary.json")
    assert all(f in result for f in SUMMARY_FIELDS)
    payload = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert payload["input_rows"] == 10 and payload["gated_out_rows"] == 3


def test_no_payload_in_log(tmp_path):
    logger = StructuredLogger("B1", log_path=tmp_path / "run.log")
    logger.event(level="INFO", stage="judge", source_row_no=7, field_name="order_no")
    logger.skip(stage="writeback", source_row_no=8, reason_code="E_HTTP")
    logger.assert_no_payload()
    logger.finish()
    text = (tmp_path / "run.log").read_text(encoding="utf-8")
    for token in ("盐酸", "注射液", "䶮", "住院号"):
        assert token not in text


def test_single_step_failure_continues():
    logger = StructuredLogger("B1")
    for i in range(5):
        if i == 2:
            logger.skip(stage="rule", source_row_no=i, reason_code="E_DATA")
        else:
            logger.event(level="INFO", stage="rule", source_row_no=i)
    assert len(logger.lines) == 5
    assert any("E_DATA" in line for line in logger.lines)
