"""判定编排：分派 → 门控 → 规则 → 产物。"""

from .engine import BatchSummary, run_slice

__all__ = ["BatchSummary", "run_slice"]
