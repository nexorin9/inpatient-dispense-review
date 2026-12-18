"""规则层：每条规则带依据出处与可判定性，查不到即「不可判定」，绝不默认合规。"""

from .limit_rules import R1, check_r1

__all__ = ["R1", "check_r1"]
