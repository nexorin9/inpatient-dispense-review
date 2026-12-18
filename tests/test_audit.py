"""T32 审计留痕测试：字段齐全 / 可反查 / 载荷不落日志扫描。"""

from __future__ import annotations

from inp_review.writeback.audit import AuditLog, AuditRecord

FULL = AuditRecord("B1", "O1", "R1", "《处方管理办法》", "卫生部令第53号",
                   "第二十五条", "为住院患者开具的麻醉药品应逐日开具", "规则层",
                   0.95, "<PHARM-01>", "2026-11-21T08:00:00", "RECEIPT-1", "v1")


def test_audit_fields_complete():
    d = FULL.as_dict()
    required = {"batch_no", "order_no", "rule_id", "basis_doc", "basis_doc_no", "basis_clause",
                "basis_quote", "layer", "confidence", "pharmacist_code",
                "pharmacist_confirmed_at", "receipt_no", "catalog_version"}
    assert set(d) == required
    assert all(d[k] not in (None, "") for k in required)


def test_reversible_to_batch_and_basis():
    log = AuditLog()
    log.append(FULL)
    rec = log.find_by_receipt("RECEIPT-1")
    assert rec and rec.batch_no == "B1" and rec.basis_doc_no == "卫生部令第53号"


def test_log_scan_no_drug_name_encounter_id_card():
    log = AuditLog()
    for i in range(10):
        log.log(batch_no="B1", level="INFO", stage="judge", source_row_no=i,
                field_name="order_no", error_code="")
    log.assert_no_payload_in_log()
    joined = "\n".join(log.log_lines)
    assert "住院号" not in joined and "䶮" not in joined
