"""运行配置：环境变量 + 阈值默认值。

凭据一律从环境变量读，代码与日志均不出现密钥。
"""

from __future__ import annotations

import os
from dataclasses import dataclass


def _env_float(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return float(raw)
    except ValueError:
        return default


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw)
    except ValueError:
        return default


@dataclass(frozen=True)
class Settings:
    """本轮可调项。改动阈值必须让分派与门控的差异可复现（记入批次摘要）。"""

    # 判定信息密度门控阈值：密度 <= 阈值即整段跳过（等于阈值也跳，见 dispatch/gate.py）
    density_threshold: float = 0.35
    # 单批上限，超过则显式提示分批（不静默截断）
    max_batch_rows: int = 20000
    # 备注截断长度（HIS 导出常见截断位置），截断须留痕
    remark_max_chars: int = 200


def load_settings() -> Settings:
    """从环境变量装载配置；未设置时用默认值。"""

    return Settings(
        density_threshold=_env_float("INP_DENSITY_THRESHOLD", 0.35),
        max_batch_rows=_env_int("INP_MAX_BATCH_ROWS", 20000),
        remark_max_chars=_env_int("INP_REMARK_MAX_CHARS", 200),
    )


# 入站 / 出站凭据位（真实端点本轮未实连，只定义位置）
HIS_BASE_URL = os.environ.get("HIS_BASE_URL", "")
HIS_API_TOKEN = os.environ.get("HIS_API_TOKEN", "")
PHARMACY_API_TOKEN = os.environ.get("PHARMACY_API_TOKEN", "")
LLM_BASE_URL = os.environ.get("LLM_BASE_URL", "")
LLM_API_KEY = os.environ.get("LLM_API_KEY", "")
LLM_MODEL = os.environ.get("LLM_MODEL", "")
