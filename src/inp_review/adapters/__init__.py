"""取数适配层：四种取数形态（只读 SQL 视图 / 文件投递 / 正式接口 / 人工台账）产出同一内部结构。"""

from .base import AdapterError, ErrorCode, MedOrderSource

__all__ = ["AdapterError", "ErrorCode", "MedOrderSource"]
