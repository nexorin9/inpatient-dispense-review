"""T5 合成数据生成器测试：可重跑 · sha256 一致 · 1000 行 · gold 隔离 · 断网可跑。"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).parent.parent
SCRIPT = ROOT / "scripts" / "synthdata.py"
GOLD = ROOT / "tests" / "gold"


def _run(out_dir: Path, seed: int = 20261121, rows: int = 1000, dirty: str = "all") -> subprocess.CompletedProcess:
    env = dict(os.environ)
    # 断网降级：清空代理，脚本不应访问网络仍能跑通
    env.pop("HTTP_PROXY", None)
    env.pop("HTTPS_PROXY", None)
    env.pop("http_proxy", None)
    env.pop("https_proxy", None)
    return subprocess.run(
        [sys.executable, str(SCRIPT), "--seed", str(seed), "--rows", str(rows),
         "--dirty", dirty, "--out-dir", str(out_dir)],
        capture_output=True, text=True, env=env,
    )


def _sha_of_dir(directory: Path) -> str:
    sys.path.insert(0, str(SCRIPT.parent))
    try:
        import synthdata
    finally:
        sys.path.pop(0)
    return synthdata.sha256_dir(directory)


def test_1000_rows_and_dirty_matrix(tmp_path):
    out = tmp_path / "stress"
    result = _run(out)
    assert result.returncode == 0, result.stdout + result.stderr
    wb = load_workbook(out / "当批住院医嘱_合成.xlsx", read_only=True, data_only=True)
    rows = list(wb.active.iter_rows(values_only=True))
    wb.close()
    # 1000 行数据 + 合并表头 + 列名行 + 脏行（空行/重复表头）
    assert len(rows) >= 1000
    marker = (out / "dirty-matrix.json").read_text(encoding="utf-8")
    for item in ("GB18030 生僻字", "合并表头", "全角数字", "超长备注截断"):
        assert item in marker


def test_same_seed_sha256_identical(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    assert _run(a).returncode == 0
    assert _run(b).returncode == 0
    assert _sha_of_dir(a) == _sha_of_dir(b)


def test_gold_not_written(tmp_path):
    before = {p.name: p.read_bytes() for p in GOLD.iterdir() if p.is_file()}
    assert _run(tmp_path / "stress").returncode == 0
    after = {p.name: p.read_bytes() for p in GOLD.iterdir() if p.is_file()}
    assert before == after, "合成数据不得写入 tests/gold/"


def test_placeholder_only_no_real_identifiers(tmp_path):
    out = tmp_path / "stress"
    assert _run(out).returncode == 0
    wb = load_workbook(out / "当批住院医嘱_合成.xlsx", read_only=True, data_only=True)
    texts = [str(c) for row in wb.active.iter_rows(values_only=True) for c in row if c]
    wb.close()
    joined = "\n".join(texts)
    assert "<ENCOUNTER-" in joined and "<ORDER-" in joined
    # 不出现拟真身份证（18 位）与拟真手机号
    import re
    assert not re.search(r"\b\d{17}[\dXx]\b", joined)
    assert not re.search(r"\b1[3-9]\d{9}\b", joined)
