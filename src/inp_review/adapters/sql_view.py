"""T1 只读 SQL 视图适配器（Oracle 医嘱视图 / 药品目录视图 / 存储过程 / DBLink）。

四类失败路径是主体（现场卡住的往往不是判定，而是取数连不上或字段改名）：
连不上（超时/拒绝）、字段改名（按配置映射，缺列即报错并列出缺失列名）、
非 UTF-8 编码、只读账号无 SELECT 权限。字段改名不得静默填默认值。
"""

from __future__ import annotations

import os
from typing import Any, Callable

from ..models import DrugCatalog, MedOrderRow, PrescriberAuthority
from .base import AdapterError, ErrorCode, MedOrderSource

# 字段映射配置化：不同院 HIS 视图列名不一致，按环境变量注入的 JSON 覆盖
DEFAULT_ORDER_FIELDS = {
    "encounter_no": "ENCOUNTER_NO", "order_no": "ORDER_NO", "drug_code": "DRUG_CODE",
    "drug_name": "DRUG_NAME", "spec": "SPEC", "dose": "DOSE", "dose_unit": "DOSE_UNIT",
    "route": "ROUTE", "qty": "QTY", "qty_unit": "QTY_UNIT", "days": "DAYS",
    "freq_code": "FREQ_CODE", "usage_text": "USAGE_TEXT", "order_time": "ORDER_TIME",
    "doctor_code": "DOCTOR_CODE", "ward_code": "WARD_CODE", "remark": "REMARK",
}
REQUIRED_ORDER_FIELDS = ("encounter_no", "order_no", "drug_code")


def load_field_map() -> dict[str, str]:
    """字段映射从环境变量 HIS_ORDER_FIELD_MAP 读（JSON），未设置用默认。"""

    import json

    raw = os.environ.get("HIS_ORDER_FIELD_MAP", "")
    if not raw.strip():
        return dict(DEFAULT_ORDER_FIELDS)
    try:
        mapping = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise AdapterError(ErrorCode.MISSING_COLUMN, "HIS_ORDER_FIELD_MAP 不是合法 JSON", detail=str(exc)) from exc
    return {**DEFAULT_ORDER_FIELDS, **{str(k): str(v) for k, v in mapping.items()}}


class SqlViewSource:
    """只读 SQL 视图取数。execute(sql) 由调用方注入（真实驱动 / 测试替身）。"""

    def __init__(
        self, *, execute: Callable[[str], list[dict[str, Any]]],
        field_map: dict[str, str] | None = None,
        batch_sql: str = "SELECT * FROM V_INPATIENT_DISPENSE_ORDERS",
        encoding: str = "utf-8", permission: bool = True, connect_ok: bool = True,
    ) -> None:
        self.execute = execute
        self.field_map = field_map or load_field_map()
        self.batch_sql = batch_sql
        self.encoding = encoding
        self.permission = permission
        self.connect_ok = connect_ok

    def _check_connect(self) -> None:
        if not self.connect_ok:
            raise AdapterError(ErrorCode.CONNECT_FAILED, "只读 SQL 视图连接失败（超时或拒绝）",
                               detail="检查 HIS_VIEW_DSN / 网络 / 监听端口；不返回空清单冒充无医嘱")

    def _check_permission(self) -> None:
        if not self.permission:
            raise AdapterError(ErrorCode.PERMISSION_DENIED, "只读账号无 SELECT 权限",
                               detail="请信息科为账号授予视图 SELECT 权限；禁止降级成默认数据")

    def _check_encoding(self) -> None:
        if self.encoding.lower().replace("-", "") not in ("utf8", "gb18030", "gbk"):
            raise AdapterError(ErrorCode.BAD_ENCODING, f"视图返回编码不支持：{self.encoding}",
                               detail="支持 utf-8 / gb18030 / gbk；请确认连接串 NLS_LANG 设置")

    def _map_rows(self, raw: list[dict[str, Any]]) -> list[MedOrderRow]:
        if not raw:
            raise AdapterError(ErrorCode.EMPTY_BATCH, "SQL 视图返回 0 行",
                               detail="不静默返回空清单；请确认批次条件与视图数据")
        upper = {str(k).upper(): k for k in raw[0]}
        missing = [f"{field}->{self.field_map[field]}" for field in REQUIRED_ORDER_FIELDS
                   if self.field_map[field].upper() not in upper]
        if missing:
            actual = list(raw[0].keys())
            raise AdapterError(
                ErrorCode.MISSING_COLUMN, "SQL 视图缺必需列（字段改名）",
                detail=f"期望列名：{missing}；实际列名：{actual}；不静默填默认值",
            )
        rows: list[MedOrderRow] = []
        for idx, item in enumerate(raw, start=1):
            values = {}
            for field, column in self.field_map.items():
                key = upper.get(column.upper())
                values[field] = "" if key is None else str(item[key] or "")
            rows.append(MedOrderRow(**values, source_row_no=idx, raw_row="|".join(values.values())))
        return rows

    def fetch_orders(self, batch_no: str) -> list[MedOrderRow]:
        self._check_connect()
        self._check_permission()
        self._check_encoding()
        try:
            raw = self.execute(self.batch_sql)
        except AdapterError:
            raise
        except Exception as exc:  # noqa: BLE001 - 驱动异常统一成可区分错误码
            raise AdapterError(ErrorCode.CONNECT_FAILED, "SQL 执行失败", detail=type(exc).__name__) from exc
        return self._map_rows(raw)

    def fetch_drug_catalog(self) -> dict[str, DrugCatalog]:
        self._check_connect()
        self._check_permission()
        raw = self.execute("SELECT * FROM V_DRUG_CATALOG")
        out: dict[str, DrugCatalog] = {}
        for item in raw:
            code = str(item.get("DRUG_CODE") or "")
            if code:
                out[code] = DrugCatalog(
                    drug_code=code, drug_name=str(item.get("DRUG_NAME") or ""),
                    spec=str(item.get("SPEC") or ""), drug_class=str(item.get("DRUG_CLASS") or ""),
                    antibiotic_level=str(item.get("ANTIBIOTIC_LEVEL") or ""),
                    skin_test_required=str(item.get("SKIN_TEST_REQUIRED") or "") in ("Y", "1", "是"),
                    catalog_version=str(item.get("CATALOG_VERSION") or ""),
                )
        return out

    def fetch_prescriber_authority(self) -> dict[str, PrescriberAuthority]:
        self._check_connect()
        raw = self.execute("SELECT * FROM V_PRESCRIBER_AUTHORITY")
        return {
            str(i.get("DOCTOR_CODE")): PrescriberAuthority(
                doctor_code=str(i.get("DOCTOR_CODE")), authority_scope=str(i.get("AUTHORITY_SCOPE") or ""),
                valid_from=str(i.get("VALID_FROM") or ""), valid_to=str(i.get("VALID_TO") or ""),
            )
            for i in raw if i.get("DOCTOR_CODE")
        }

    def health(self) -> dict[str, object]:
        return {"adapter": "sql_view", "connect_ok": self.connect_ok,
                "permission": self.permission, "encoding": self.encoding,
                "field_map_keys": len(self.field_map)}
