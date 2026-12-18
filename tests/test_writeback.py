"""T32 重试退避队列测试：耗尽进失败队列并显式报错 / 载荷不落日志。"""

from __future__ import annotations

import httpx

from inp_review.writeback.audit import AuditLog, AuditRecord
from inp_review.writeback.his_client import ConfirmedItem, HisWritebackClient
from inp_review.writeback.retry import RetryQueue


def _item(order="O1"):
    return ConfirmedItem(batch_no="B1", order_no=order, rule_id="R1",
                         basis_clause="第二十五条", basis_quote="逐日开具", layer="规则层",
                         pharmacist_code="P", pharmacist_confirmed_at="T", catalog_version="v1", confidence=0.9)


def test_retry_exhausted_goes_to_failed_queue():
    calls = []

    def handler(req):
        calls.append(1)
        return httpx.Response(503, json={"error": "down"})

    client = HisWritebackClient(base_url="http://his.test", transport=httpx.MockTransport(handler))
    q = RetryQueue(client, max_retries=2)
    result = q.submit(_item())
    assert not result.ok
    assert len(q.failed) == 1 and len(calls) == 3
    assert "503" in " ".join(q.describe_failures()) or "E_HTTP" in " ".join(q.describe_failures())


def test_requeue_failed_same_idempotency_key():
    state = {"first": True}

    def handler(req):
        if state["first"]:
            state["first"] = False
            return httpx.Response(503, json={})
        return httpx.Response(200, json={"receipt_no": "R1"})

    client = HisWritebackClient(base_url="http://his.test", transport=httpx.MockTransport(handler))
    q = RetryQueue(client, max_retries=0)
    q.submit(_item())
    assert len(q.failed) == 1
    results = q.requeue_failed()
    assert results[0].ok and q.failed == []


def test_credential_error_no_retry():
    calls = []

    def handler(req):
        calls.append(1)
        return httpx.Response(401, json={})

    q = RetryQueue(HisWritebackClient(base_url="http://his.test", transport=httpx.MockTransport(handler)), max_retries=2)
    q.submit(_item())
    assert len(calls) == 1, "凭据无效不重试"


def test_audit_record_reversible():
    log = AuditLog()
    log.append(AuditRecord("B1", "O1", "R1", "《处方管理办法》", "卫生部令第53号",
                           "第二十五条", "逐日开具", "规则层", 0.95, "P", "T", "RECEIPT-1", "v1"))
    assert log.find_by_order("O1")[0].basis_clause == "第二十五条"
    assert log.find_by_receipt("RECEIPT-1").order_no == "O1"


def test_no_payload_in_log():
    log = AuditLog()
    log.log(batch_no="B1", level="ERROR", stage="writeback", source_row_no=7,
            field_name="order_no", error_code="E_HTTP")
    # 故意把载荷字段写进日志应被断言拦住
    log.log_lines.append('{"drug_name":"盐酸哌替啶注射液","encounter_no":"<E-1>","id_card":"110101199001011234"}')
    try:
        log.assert_no_payload_in_log()
    except AssertionError:
        pass
    else:
        raise AssertionError("载荷入日志应被断言拦住")
    log.log_lines.pop()
    log.assert_no_payload_in_log()
