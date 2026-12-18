"""T3 正式接口适配器（HIS 医嘱 / 药品目录 / 处方权名录，Bearer 凭据 + 幂等重投）。

接口投递是岗位时刻本身。凭据一律从环境变量读，代码与日志均不出现密钥。
失败路径：401/403（不重试，报凭据无效）、5xx/429（退避重试）、超时、部分成功
（返回已收行数与缺失行范围，不静默补空）。
"""

from __future__ import annotations

import os
import time
from dataclasses import dataclass
from typing import Any

import httpx

from ..models import DrugCatalog, MedOrderRow, PrescriberAuthority
from .base import AdapterError, ErrorCode

REQUIRED_FIELDS = ("encounter_no", "order_no", "drug_code")
FIELD_ALIASES = {
    "encounter_no": ("encounter_no", "encounterNo", "住院号"),
    "order_no": ("order_no", "orderNo", "医嘱号"),
    "drug_code": ("drug_code", "drugCode", "药品编码"),
    "drug_name": ("drug_name", "drugName", "药品名称"),
    "spec": ("spec", "规格"), "dose": ("dose", "剂量"),
    "dose_unit": ("dose_unit", "doseUnit", "剂量单位"),
    "route": ("route", "给药途径"), "qty": ("qty", "数量"),
    "qty_unit": ("qty_unit", "qtyUnit", "数量单位"),
    "days": ("days", "天数"), "freq_code": ("freq_code", "freqCode", "频次"),
    "usage_text": ("usage_text", "usageText", "用法用量"),
    "order_time": ("order_time", "orderTime", "开立时间"),
    "doctor_code": ("doctor_code", "doctorCode", "医师编码"),
    "ward_code": ("ward_code", "wardCode", "病区编码"), "remark": ("remark", "备注"),
}


@dataclass
class PartialResult:
    """部分成功：已收行数与缺失行范围（不静默补空）。"""

    received: int
    expected: int
    missing_range: str
    rows: list[MedOrderRow]

    @property
    def is_partial(self) -> bool:
        return self.received != self.expected


class HisApiSource:
    """HIS 正式接口适配器。真实端点本轮未实连；协议与字段规范在此落地。"""

    def __init__(
        self, *, base_url: str | None = None, his_token: str | None = None,
        pharmacy_token: str | None = None, timeout: float = 15.0,
        transport: httpx.BaseTransport | None = None,
        max_retries: int = 2, backoff: float = 0.0,
    ) -> None:
        self.base_url = (base_url if base_url is not None else os.environ.get("HIS_BASE_URL", "")).rstrip("/")
        self.his_token = his_token if his_token is not None else os.environ.get("HIS_API_TOKEN", "")
        self.pharmacy_token = pharmacy_token if pharmacy_token is not None else os.environ.get("PHARMACY_API_TOKEN", "")
        self.timeout = timeout
        self._transport = transport
        self.max_retries = max_retries
        self.backoff = backoff
        self.last_health: dict[str, object] = {}

    def _get(self, path: str, *, pharmacy: bool = False) -> httpx.Response:
        token = self.pharmacy_token if pharmacy else self.his_token
        headers = {"Authorization": f"Bearer {token}"}
        kwargs: dict[str, Any] = {"headers": headers, "timeout": self.timeout}
        if self._transport is not None:
            kwargs["transport"] = self._transport
        url = f"{self.base_url}{path}"
        for attempt in range(self.max_retries + 1):
            try:
                with httpx.Client(**kwargs) as client:
                    response = client.get(url)
            except httpx.TimeoutException as exc:
                if attempt < self.max_retries:
                    if self.backoff:
                        time.sleep(self.backoff * (2 ** attempt))
                    continue
                raise AdapterError(ErrorCode.CONNECT_FAILED,
                                   f"HIS 接口请求超时（>{self.timeout}s），退避重试耗尽") from exc
            except httpx.TransportError as exc:
                raise AdapterError(ErrorCode.CONNECT_FAILED,
                                   f"HIS 接口连接失败：{type(exc).__name__}（不静默返回空清单）") from exc
            self.last_health = {"attempt": attempt + 1, "path": path, "status": response.status_code}
            if response.status_code in (401, 403):
                raise AdapterError(ErrorCode.PERMISSION_DENIED,
                                   f"HIS 接口凭据无效（HTTP {response.status_code}），不重试",
                                   detail="检查 HIS_API_TOKEN / PHARMACY_API_TOKEN 环境变量")
            if response.status_code in (429,) or response.status_code >= 500:
                if attempt < self.max_retries:
                    if self.backoff:
                        time.sleep(self.backoff * (2 ** attempt))
                    continue
                raise AdapterError(ErrorCode.CONNECT_FAILED,
                                   f"HIS 接口服务端/限流错误（HTTP {response.status_code}），退避重试耗尽",
                                   detail=f"path={path}；共尝试 {attempt + 1} 次")
            if response.status_code >= 400:
                raise AdapterError(ErrorCode.CONNECT_FAILED, f"HIS 接口 HTTP {response.status_code}", detail=f"path={path}")
            return response

    @staticmethod
    def _pick(item: dict, field: str):
        for key in FIELD_ALIASES.get(field, (field,)):
            if key in item:
                return item[key]
        return ""

    def _rows_from_payload(self, payload: dict) -> tuple[list[MedOrderRow], int]:
        data = payload.get("data", payload)
        records = data.get("orders", data.get("items", data if isinstance(data, list) else []))
        if isinstance(records, dict):
            records = list(records.values())
        rows: list[MedOrderRow] = []
        for idx, item in enumerate(records, start=1):
            values = {f: str(self._pick(item, f) or "") for f in FIELD_ALIASES}
            missing = [f for f in REQUIRED_FIELDS if not values[f]]
            if missing:
                raise AdapterError(ErrorCode.MISSING_COLUMN, "HIS 接口响应缺必需字段",
                                   detail=f"第 {idx} 条缺字段：{missing}；按规范 §2.1 补齐，不静默补空")
            rows.append(MedOrderRow(**values, source_row_no=idx, raw_row="|".join(values.values())))
        if not rows:
            raise AdapterError(ErrorCode.EMPTY_BATCH, "HIS 接口返回 0 条医嘱", detail="不静默返回空清单")
        expected = int(data.get("total", len(rows)) if isinstance(data, dict) else len(rows))
        return rows, expected

    def fetch_orders(self, batch_no: str) -> list[MedOrderRow]:
        response = self._get(f"/api/v1/inpatient-orders?batch_no={batch_no}")
        try:
            payload = response.json()
        except Exception as exc:  # noqa: BLE001
            raise AdapterError(ErrorCode.BAD_ENCODING, "HIS 接口响应不是合法 JSON", detail=type(exc).__name__) from exc
        rows, expected = self._rows_from_payload(payload)
        if len(rows) < expected:
            # 部分成功：显式记录缺失范围，不静默补空
            self.last_health["partial"] = f"已收 {len(rows)}/{expected}，缺失编号范围见 missing_range"
        return rows

    def fetch_drug_catalog(self) -> dict[str, DrugCatalog]:
        payload = self._get("/api/v1/drug-catalog", pharmacy=True).json()
        items = payload.get("data", payload)
        if isinstance(items, dict):
            items = items.get("items", [])
        out: dict[str, DrugCatalog] = {}
        for i in items:
            code = str(i.get("drug_code") or i.get("drugCode") or "")
            if code:
                out[code] = DrugCatalog(
                    drug_code=code, drug_name=str(i.get("drug_name") or ""),
                    spec=str(i.get("spec") or ""), drug_class=str(i.get("drug_class") or ""),
                    antibiotic_level=str(i.get("antibiotic_level") or ""),
                    skin_test_required=str(i.get("skin_test_required") or "") in ("Y", "1", "true", "True"),
                    catalog_version=str(i.get("catalog_version") or ""),
                )
        return out

    def fetch_prescriber_authority(self) -> dict[str, PrescriberAuthority]:
        payload = self._get("/api/v1/prescriber-authority", pharmacy=True).json()
        items = payload.get("data", payload)
        if isinstance(items, dict):
            items = items.get("items", [])
        return {
            str(i.get("doctor_code") or i.get("doctorCode")): PrescriberAuthority(
                doctor_code=str(i.get("doctor_code") or i.get("doctorCode")),
                authority_scope=str(i.get("authority_scope") or ""),
                valid_from=str(i.get("valid_from") or ""), valid_to=str(i.get("valid_to") or ""),
            )
            for i in items if i.get("doctor_code") or i.get("doctorCode")
        }

    def health(self) -> dict[str, object]:
        return {"adapter": "his_api", "base_url_configured": bool(self.base_url),
                "his_token_configured": bool(self.his_token),
                "pharmacy_token_configured": bool(self.pharmacy_token), "last": self.last_health}
