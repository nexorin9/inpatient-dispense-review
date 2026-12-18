"""令牌层的回归测试：生成物不漂移、控件覆盖够、裸色值不外溢、图标齐三档。

这些断言守的是「令牌先行」这条纪律本身：色值只允许出现在 theme.py，
theme.qss 覆盖够控件，图标不许用 emoji 顶替。
"""

from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
HEX_RE = re.compile(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b")
EMOJI_RE = re.compile(
    "[\U0001F300-\U0001FAFF\U00002600-\U000027BF\U0001F1E6-\U0001F1FF\U00002B00-\U00002BFF]"
)
# 令牌层文件：允许出现裸色值与令牌字典
TOKEN_FILES = {"theme.py", "theme.qss", "tokens.json", "DESIGN.md"}


@pytest.fixture(scope="module")
def theme_module():
    """按路径加载项目根的 theme.py（它不在包内，是独立令牌真源）。"""

    spec = importlib.util.spec_from_file_location("inp_theme", ROOT / "theme.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_generated_qss_matches_token_source(theme_module):
    """theme.qss / tokens.json 必须与 theme.py 一致（改了令牌没重新生成要报错）。"""

    assert theme_module.QSS_PATH.read_text(encoding="utf-8") == theme_module.render_qss()
    assert theme_module.TOKENS_JSON_PATH.read_text(encoding="utf-8") == theme_module.build_tokens_json()


def test_qss_covers_at_least_ten_control_classes(theme_module):
    """机检要求 ≥10 类控件；这里按生成器声明的清单逐个核对是否真的写进 QSS。

    「声明了就要真的有」—— 声明清单与 QSS 选择器必须一一对上，避免出现
    「清单里写了 QScrollBar，QSS 里却没有」的假覆盖。
    """

    qss = theme_module.QSS_PATH.read_text(encoding="utf-8")
    selectors = set(re.findall(r"\b(Q[A-Za-z]+)\b(?=\s*(?:,|\{|:))", qss))
    declared = list(theme_module.TOKENS["covered_controls"])
    missing = [c for c in declared if c not in selectors]
    assert missing == [], f"声明覆盖但 QSS 里没有的控件：{missing}"
    assert len(declared) >= 10
    for required in ("QMainWindow", "QTableView", "QHeaderView", "QScrollBar", "QToolTip"):
        assert required in selectors


def test_qss_declares_focus_and_reduced_motion_contract(theme_module):
    """焦点可见样式与动效降级契约键必须在 QSS 里可见。"""

    qss = theme_module.QSS_PATH.read_text(encoding="utf-8")
    assert ":focus" in qss
    assert theme_module.TOKENS["motion_reduced_key"] in qss
    # 焦点不得靠 outline:none 了事：每个 focus 规则都要带可见的描边色
    focus_rules = [line for line in qss.splitlines() if ":focus" in line]
    assert focus_rules
    assert all("outline: none" not in rule for rule in focus_rules)


def test_no_bare_hex_outside_token_layer():
    """产品代码与脚本不得出现裸色值（只有令牌层允许）。

    范围只看 ``src/`` 与 ``scripts/``：测试文件本身要断言具体色值，属正常。
    """

    offenders = []
    for base in (ROOT / "src", ROOT / "scripts"):
        for path in base.rglob("*"):
            if not path.is_file() or path.suffix.lower() not in {".py", ".qss", ".css", ".js"}:
                continue
            if path.name in TOKEN_FILES:
                continue
            if any(part in {"__pycache__", ".git", "out"} for part in path.parts):
                continue
            count = len(HEX_RE.findall(path.read_text(encoding="utf-8", errors="ignore")))
            if count:
                offenders.append((path.relative_to(ROOT).as_posix(), count))
    assert offenders == []


def test_no_emoji_used_as_icon():
    """禁止 emoji 当图标（机检 EMOJI_ICON 的前置自检）。"""

    offenders = []
    for path in ROOT.rglob("*"):
        if not path.is_file() or path.suffix.lower() not in {".py", ".qss", ".css", ".html"}:
            continue
        if any(part in {"__pycache__", ".git", "out", "design-system"} for part in path.parts):
            continue
        count = len(EMOJI_RE.findall(path.read_text(encoding="utf-8", errors="ignore")))
        if count:
            offenders.append((path.relative_to(ROOT).as_posix(), count))
    assert offenders == []


def test_tokens_json_carries_the_expected_groups(theme_module):
    payload = json.loads(theme_module.TOKENS_JSON_PATH.read_text(encoding="utf-8"))
    tokens = payload["tokens"]
    for group in ("color", "font", "space", "radius", "duration", "size"):
        assert group in tokens
    assert tokens["color"]["primary"] == "#175CD3"
    assert tokens["color"]["danger"] == "#B42318"
    assert tokens["font"]["numeric_variant"] == "tabular-nums"
    assert tokens["duration"] == {"fast": 120, "base": 180, "panel": 240}


def test_icons_exist_in_three_sizes():
    """Lucide 图标 14 / 16 / 20 三档齐备，且 QSS 内嵌的预着色派生也在。"""

    icons = ROOT / "assets" / "icons"
    for size in (14, 16, 20):
        folder = icons / str(size)
        assert folder.is_dir(), f"缺少 {size}px 图标目录"
        names = sorted(p.stem for p in folder.glob("*.svg"))
        assert len(names) >= 20
        for required in ("check", "x", "circle-alert", "triangle-alert", "download"):
            assert required in names
    assert (ROOT / "assets" / "ui" / "arrow-down.svg").exists()
    assert (ROOT / "assets" / "ui" / "check-on-primary.svg").exists()
    assert (icons / "LICENSE.txt").exists()


def test_loader_replaces_assets_placeholder():
    """theme_loader 把 {ASSETS} 占位符换成 assets 绝对路径，QSS 才能找到图。"""

    from inp_review.ui import theme_loader

    qss = theme_loader.load_qss()
    assert "{{ASSETS}}" not in qss
    assert str(theme_loader.assets_dir()) in qss
    tokens = theme_loader.tokens()
    assert tokens["color"]["primary"] == "#175CD3"


def test_motion_duration_respects_reduced_motion():
    """降级契约：reduced_motion 时长归零。"""

    from inp_review.ui import theme_loader

    assert theme_loader.motion_duration("panel") == 240
    assert theme_loader.motion_duration("panel", reduced_motion=True) == 0
