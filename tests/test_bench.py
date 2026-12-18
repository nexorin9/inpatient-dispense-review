"""T39 benchmark 测试：七组实测数字 / 1000 行规模 / 30 行对照 / 估算不进结论行。"""

from __future__ import annotations

import json
from pathlib import Path

from inp_review.bench.benchmark import benchmark, benchmark_30_vs_1000, measure_product

ROOT = Path(__file__).parent.parent
STRESS = ROOT / "tests" / "stress"
SAMPLES = ROOT / "tests" / "samples"
REPORT = ROOT / "reports" / "bench.json"


def test_bench_report_seven_numbers_measured():
    payload = json.loads(REPORT.read_text(encoding="utf-8"))
    required = ("input_rows", "gated_out_rows", "verdict_rows", "elapsed_ms", "agreement",
                "recall_measured", "false_positive_measured", "missed_measured", "net_gain_measured")
    for key in required:
        assert key in payload, key
    assert payload["input_rows"] == 1000
    assert payload["elapsed_ms"] <= 180000, "单批 1000 行 ≤3 分钟"
    assert payload["agreement"] >= 0.95
    assert "本轮实测" in payload["conclusion"]
    assert "估算" in payload["estimate_from_ideas"]
    assert "30–40 分钟" not in payload["conclusion"], "估算不进结论行"


def test_1000_rows_scale_measured():
    orders = STRESS / "当批住院医嘱_合成.xlsx"
    catalog = STRESS / "院内药品目录_合成.xlsx"
    rows, gated, verdicts, elapsed = measure_product(orders, catalog)
    assert rows == 1000 and elapsed <= 180000
    assert gated > 0 and verdicts > 0


def test_30_vs_1000_timing_caliber():
    r = benchmark_30_vs_1000(
        STRESS / "当批住院医嘱_合成.xlsx",
        SAMPLES / "当批住院医嘱_合成.xlsx",
        STRESS / "院内药品目录_合成.xlsx",
    )
    assert r["rows1000_elapsed_ms"] > 0 and r["rows30_elapsed_ms"] > 0
    assert "per_row_ms_at_1000" in r and "per_row_ms_at_30" in r


def test_bench_cli_reproducible(tmp_path):
    """benchmark 可复跑出报告（数字为实测，非写死）。"""

    out = tmp_path / "bench.json"
    orders = STRESS / "当批住院医嘱_合成.xlsx"
    catalog = STRESS / "院内药品目录_合成.xlsx"
    result = benchmark(orders, catalog, out)
    assert out.exists() and result.input_rows == 1000
    assert result.elapsed_ms > 0
