"""形态分派 · 判定信息密度 · 门控 —— 本产品的核心段。

对应源产品的「按内容形态分派 → 估算冗余 → 门控跳过」主路径，
指标语义换成「这一行有多少可判定的信息」。
"""

from .density import DensityResult, estimate_density
from .gate import GateResult, SkippedRow, apply_gate
from .router import DispatchEntry, dispatch_rows

__all__ = [
    "DensityResult",
    "DispatchEntry",
    "GateResult",
    "SkippedRow",
    "apply_gate",
    "dispatch_rows",
    "estimate_density",
]
