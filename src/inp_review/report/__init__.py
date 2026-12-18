"""产物落盘：判定表 / 批次摘要。"""

from .verdicts import VERDICT_COLUMNS, write_verdicts_csv

__all__ = ["VERDICT_COLUMNS", "write_verdicts_csv"]
