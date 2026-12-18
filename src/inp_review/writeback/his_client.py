"""出站写回：HIS 药事干预留痕客户端（幂等键 + 回执号 + 字段规范）。

唯一出站写出口：药师确认后的干预留痕幂等写回 HIS，拿回执号。
写回对象是留痕，不是退药、不是改医嘱、不是代签、不推进任何临床状态。
幂等键 = sha256(batch_no|order_no|rule_id)，同批重投不产生第二条留痕。

请求体字段严格按 spec.md §2.3；未确认条目出现在写回请求里 → 测试失败。
"""

from __future__ import annotations

import hashlib
import json
import os
from dataclasses import asdict, dataclass
from typing import Any

import httpx

from ..review.confirm import ConfirmLedger, ItemState


REQUIRED_REQUEST_FIELDS = (
    "batch_no", "order_no", "rule_id", "basis_clause", "basis_quote", "layer",
    "pharmacist_code", "pharmacist_confirmed_at", "catalog_version", "confidence",
)


def idempotency_key(batch_no: str, order_no: str, rule_id: str) -> str:
    return hashlib.sha256(f"{batch_no}|{order_no}|{rule_id}".encode("utf-8")).hexdigest()


@dataclass
class ConfirmedItem:
    """一条待写回的已确认条目（依据 + 确认信息齐全）。"""

    batch_no: str
    order_no: str
    rule_id: str
    basis_clause: str
    basis_quote: str
    layer: str
    pharmacist_code: str
    pharmacist_confirmed_at: str
    catalog_version: str
    confidence: float

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class WritebackResult:
    ok: bool
    receipt_no: str
    status_code: int
    error_code: str = ""

    def as_dict(self) -> dict[str, object]:
        return asdict(self)


class HisWritebackClient:
    """POST {his_base_url}/api/v1/medication-interventions。"""

    def __init__(
        self, *, base_url: str | None = None, api_token: str | None = None,
        transport: httpx.BaseTransport | None = None, timeout: float = 15.0,
    ) -> None:
        self.base_url = (base_url if base_url is not None else os.environ.get("HIS_BASE_URL", "")).rstrip("/")
        self.api_token = api_token if api_token is not None else os.environ.get("HIS_API_TOKEN", "")
        self._transport = transport
        self.timeout = timeout
        self._seen_keys: set[str] = set()
        self._receipts: dict[str, str] = {}

    def _url(self) -> str:
        return f"{self.base_url}/api/v1/medication-interventions"

    def write(self, item: ConfirmedItem, *, ledger: ConfirmLedger | None = None) -> WritebackResult:
        """写回一条已确认留痕；同幂等键重投返回原回执，不产生第二条留痕。"""

        key = idempotency_key(item.batch_no, item.order_no, item.rule_id)
        if key in self._seen_keys:
            return WritebackResult(True, self._receipts[key], 200)  # 本地幂等：重投不重复写
        payload = item.as_dict()
        missing = [f for f in REQUIRED_REQUEST_FIELDS if f not in payload]
        if missing:
            return WritebackResult(False, "", 0, "E_MISSING_FIELD")
        # 只有已确认条目能写回（结构断言：调用方必须从 ledger 的 writeback_candidates 取）
        if ledger is not None and (item.order_no, item.rule_id) not in ledger.writeback_candidates():
            return WritebackResult(False, "", 0, "E_UNCONFIRMED")
        headers = {"Authorization": f"Bearer {self.api_token}", "Idempotency-Key": key}
        kwargs: dict[str, Any] = {"headers": headers, "timeout": self.timeout}
        if self._transport is not None:
            kwargs["transport"] = self._transport
        try:
            with httpx.Client(**kwargs) as client:
                response = client.post(self._url(), json=payload)
        except httpx.TimeoutException:
            return WritebackResult(False, "", 0, "E_TIMEOUT")
        except httpx.TransportError:
            return WritebackResult(False, "", 0, "E_CONNECT")
        if response.status_code in (401, 403):
            return WritebackResult(False, "", response.status_code, "E_CREDENTIAL")
        if response.status_code >= 400:
            return WritebackResult(False, "", response.status_code, "E_HTTP")
        try:
            body = response.json()
        except Exception:  # noqa: BLE001
            return WritebackResult(False, "", response.status_code, "E_BAD_RESPONSE")
        receipt = str(body.get("receipt_no") or body.get("receiptNo") or "").strip()
        if not receipt:
            return WritebackResult(False, "", response.status_code, "E_RECEIPT_MISSING")
        self._seen_keys.add(key)
        self._receipts[key] = receipt
        return WritebackResult(True, receipt, response.status_code)

    def write_batch(self, items: list[ConfirmedItem], *, ledger: ConfirmLedger | None = None) -> list[WritebackResult]:
        """批次写回：逐条幂等；某条失败不影响其他条（失败进重试队列，见 retry.py）。"""

        return [self.write(i, ledger=ledger) for i in items]
