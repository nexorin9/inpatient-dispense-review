"""取数适配层底座：统一错误码 + MedOrderSource 协议。

错误码可区分，供上层降级与日志区分；任何取数失败都显式抛出，不静默返回空清单。
"""

from __future__ import annotations

from enum import Enum
from typing import Protocol, runtime_checkable

from ..models import DrugCatalog, MedOrderRow, PrescriberAuthority


class ErrorCode(str, Enum):
    """取数适配层的可区分错误码。"""

    CONNECT_FAILED = "E_CONNECT"
    MISSING_COLUMN = "E_MISSING_COLUMN"
    BAD_ENCODING = "E_ENCODING"
    PERMISSION_DENIED = "E_PERMISSION"
    IDEMPOTENCY_CONFLICT = "E_IDEMPOTENCY"
    EMPTY_BATCH = "E_EMPTY_BATCH"
    ENTITY_BINDING = "E_ENTITY_BINDING"
    UNREADABLE_FILE = "E_UNREADABLE_FILE"


class AdapterError(Exception):
    """带错误码的取数失败。"""

    def __init__(self, code: ErrorCode, message: str, *, detail: str = "") -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.detail = detail

    def __str__(self) -> str:  # pragma: no cover - 展示用
        return f"[{self.code.value}] {self.message}" + (f"；{self.detail}" if self.detail else "")


@runtime_checkable
class MedOrderSource(Protocol):
    """取数形态的共同接口：拉一批医嘱 + 拉院内心数据 + 报自身健康状态。"""

    def fetch_orders(self, batch_no: str) -> list[MedOrderRow]:
        """拉取一批当批待发药住院医嘱。失败抛 AdapterError。"""

    def fetch_drug_catalog(self) -> dict[str, DrugCatalog]:
        """拉取院内药品目录，按院内药品码索引。失败抛 AdapterError。"""

    def fetch_prescriber_authority(self) -> dict[str, PrescriberAuthority]:
        """拉取处方权医师名录，按医师编码索引。失败抛 AdapterError。"""

    def health(self) -> dict[str, object]:
        """自述健康状态（端点、凭据位是否就位、最近一次取数结果）。"""
