"""T40 金标准全量回归：pytest 全绿 + 分层混淆矩阵四数达门槛 + 样本来源声明。"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from inp_review.rules.regression import run_gold
from inp_review.review.parity import run_parity

ROOT = Path(__file__).parent.parent
REPORT = ROOT / "reports" / "gold-matrix.md"
SAMPLES = ROOT / "tests" / "samples"


def test_rule_layer_thresholds():
    m = run_gold()
    assert m.precision >= 0.92 and m.recall >= 0.85 and m.refusal_rate >= 0.10


def test_report_contains_both_layers_and_parity():
    """重生成报告：规则层与语义层三数 + 对拍一致率（T40 proof）。"""

    from inp_review.rules.regression import write_report
    from inp_review.semantic.judge import judge_report_text

    matrix = run_gold()
    parity = run_parity(SAMPLES / "当批提药单样例.xlsx", SAMPLES / "院内药品目录.xlsx")
    text = write_report(matrix, REPORT, layer="规则层 + 语义层（分层）")
    with REPORT.open("a", encoding="utf-8") as handle:
        handle.write("\n" + judge_report_text() + "\n")
        handle.write(f"\n## 对拍一致率（压缩 vs 不压缩）\n\n"
                     f"{parity.agreement:.4f}（门槛 ≥0.95，{'通过' if parity.passed else '未通过'}）\n")
    body = REPORT.read_text(encoding="utf-8")
    for token in ("precision", "recall", "拒判率", "语义层", "对拍一致率", "tests/gold/cases.json", "负样本"):
        assert token in body, token
    assert parity.agreement >= 0.95


def test_full_pytest_green():
    # 用哨兵环境变量阻断子进程再次进入本测试导致的无限递归；
    # 子进程只验证除本文件以外的全量用例，本文件自身由外层直接断言。
    if os.environ.get("INP_SKIP_NESTED_FULLRUN") == "1":
        pytest.skip("嵌套子进程跳过全量复跑，避免递归")
    env = dict(os.environ, INP_SKIP_NESTED_FULLRUN="1")
    with tempfile.TemporaryDirectory(prefix="inp-pytest-") as tmp:
        env["TMPDIR"] = tmp
        result = subprocess.run([sys.executable, "-m", "pytest", "tests/", "-q"],
                                capture_output=True, text=True, cwd=ROOT, env=env)
    assert result.returncode == 0, result.stdout[-2000:] + result.stderr[-2000:]
