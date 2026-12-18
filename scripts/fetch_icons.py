#!/usr/bin/env python3
"""抓取 Lucide 图标（ISC）到 assets/icons/，并生成 QSS 用的预着色派生图。

用法::

    python scripts/fetch_icons.py            # 抓取（需要外网）
    python scripts/fetch_icons.py --force    # 已存在也重抓

产物：
    assets/icons/{14,16,20}/<name>.svg   Lucide 原始几何（stroke=currentColor，运行期着色）
    assets/ui/arrow-down.svg             QSS 预着色派生（QComboBox 下拉箭头）
    assets/ui/check-on-primary.svg       QSS 预着色派生（勾选框选中标记）
    assets/icons/LICENSE.txt             Lucide 许可与来源说明

图标资产已随仓库提交，运行期不需要外网；本脚本只在需要增补图标时重跑。
"""

from __future__ import annotations

import argparse
import importlib.util
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ICONS_DIR = ROOT / "assets" / "icons"
QSS_DIR = ROOT / "assets" / "ui"
LUCIDE_VERSION = "0.469.0"
BASE_URL = f"https://unpkg.com/lucide-static@{LUCIDE_VERSION}/icons"

SIZES = (14, 16, 20)

# 图标清单：名称 → 在本产品里的用途（中文，说明为什么需要这个图标）
ICON_MANIFEST: dict[str, str] = {
    "check": "药师确认一条待确认条目",
    "x": "驳回一条条目（带理由）",
    "circle-alert": "违规 / 阻断级判定",
    "triangle-alert": "待确认 / 临界判定",
    "info": "不可判定 / 说明性提示",
    "circle-check": "已通过 / 已闭环",
    "shield-check": "合规复核产品标识",
    "search": "按医嘱号 / 药品检索",
    "refresh-cw": "重新拉取当批医嘱",
    "download": "导出《发药前待确认清单》",
    "file-text": "HIS 导出的提药单文件",
    "chevron-down": "行内抽屉展开 / 收起",
    "chevron-right": "跳转详情",
    "clipboard-list": "待确认清单",
    "list-checks": "全部确认",
    "clock": "批次时间 / 历史批次",
    "history": "批次账（跨天可查）",
    "pill": "药品 / 医嘱行",
    "printer": "打印清单交科",
    "trash-2": "清理临时数据",
    "settings": "设置",
    "filter": "筛选待确认条目",
    "unplug": "院内脱敏模式（拒绝一切外发）",
    "loader-circle": "取数 / 判定进行中",
    "circle-help": "字段说明与帮助",
}

# QSS 预着色派生：图标名 → (输出文件名, 描边色的令牌路径, 尺寸)
QSS_DERIVATIVES = (
    ("chevron-down", "arrow-down.svg", "color.text_muted", 16),
    ("check", "check-on-primary.svg", "color.on_primary", 16),
)


def _tokens() -> dict:
    """读项目根 theme.py 的令牌字典（色值真源，不在本脚本里写死）。"""

    spec = importlib.util.spec_from_file_location("inp_theme", ROOT / "theme.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.TOKENS


def _token_color(tokens: dict, path: str) -> str:
    node = tokens
    for part in path.split("."):
        node = node[part]
    return str(node)

LICENSE_TEXT = f"""\
Lucide 图标（ISC License）

来源：https://lucide.dev  ·  版本：lucide-static v{LUCIDE_VERSION}
下载源：{BASE_URL}/<icon-name>.svg

Copyright (c) for portions of Lucide are held by Cole Bemis 2013-2022 as part of Feather (MIT).
All other copyright (c) for Lucide are held by Lucide Contributors 2022.

Permission to use, copy, modify, and/or distribute this software for any purpose with or
without fee is hereby granted, provided that the above copyright notice and this permission
notice appear in all copies.

THE SOFTWARE IS PROVIDED "AS IS" AND THE AUTHOR DISCLAIMS ALL WARRANTIES WITH REGARD TO THIS
SOFTWARE INCLUDING ALL IMPLIED WARRANTIES OF MERCHANTABILITY AND FITNESS. IN NO EVENT SHALL THE
AUTHOR BE LIABLE FOR ANY SPECIAL, DIRECT, INDIRECT, OR CONSEQUENTIAL DAMAGES OR ANY DAMAGES
WHATSOEVER RESULTING FROM LOSS OF USE, DATA OR PROFITS, WHETHER IN AN ACTION OF CONTRACT,
NEGLIGENCE OR OTHER TORTIOUS ACTION, ARISING OUT OF OR IN CONNECTION WITH THE USE OR
PERFORMANCE OF THIS SOFTWARE.

本目录下的 SVG 为 Lucide 原始几何（stroke=currentColor，运行期由 QSvgRenderer 着色）；
assets/ui/ 下为同几何的预着色派生（供 QSS 的 image: 属性使用）。
"""


def _fetch(name: str) -> str:
    """下载一个 Lucide SVG 文本。"""

    url = f"{BASE_URL}/{name}.svg"
    try:
        with urllib.request.urlopen(url, timeout=30) as resp:  # noqa: S310 - 固定 https 白名单源
            return resp.read().decode("utf-8")
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"图标 {name} 下载失败：HTTP {exc.code}（{url}）") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"图标 {name} 下载失败：网络不可用（{url}）——{exc.reason}") from exc


def _resize(svg: str, size: int) -> str:
    """把 Lucide 的 24×24 画布改写为目标像素尺寸（viewBox 不变，几何等比缩放）。"""

    out = re.sub(r'width="\d+"', f'width="{size}"', svg, count=1)
    out = re.sub(r'height="\d+"', f'height="{size}"', out, count=1)
    return out


def _colorize(svg: str, color: str) -> str:
    """把 currentColor 换成固定描边色（QSS 的 image: 不认 currentColor）。"""

    return svg.replace('stroke="currentColor"', f'stroke="{color}"')


def _strip_license_comment(svg: str) -> str:
    return re.sub(r"<!--.*?-->\s*", "", svg, count=1, flags=re.S)


def fetch_all(force: bool = False) -> int:
    for size in SIZES:
        (ICONS_DIR / str(size)).mkdir(parents=True, exist_ok=True)
    QSS_DIR.mkdir(parents=True, exist_ok=True)

    cache: dict[str, str] = {}
    for name in ICON_MANIFEST:
        need = force or any(
            not (ICONS_DIR / str(size) / f"{name}.svg").exists() for size in SIZES
        )
        if need:
            cache[name] = _strip_license_comment(_fetch(name))

    written = 0
    for name, svg in cache.items():
        for size in SIZES:
            target = ICONS_DIR / str(size) / f"{name}.svg"
            target.write_text(_resize(svg, size), encoding="utf-8")
            written += 1

    tokens = _tokens()
    for name, filename, color_path, size in QSS_DERIVATIVES:
        base = cache.get(name) or _strip_license_comment(_fetch(name))
        color = _token_color(tokens, color_path)
        (QSS_DIR / filename).write_text(_colorize(_resize(base, size), color), encoding="utf-8")
        written += 1

    (ICONS_DIR / "LICENSE.txt").write_text(LICENSE_TEXT, encoding="utf-8")
    written += 1

    print(f"图标资产：{len(ICON_MANIFEST)} 个 × {len(SIZES)} 档 + QSS 派生，写入 {written} 个文件")
    print(f"目录：{ICONS_DIR}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="抓取 Lucide 图标到 assets/icons/")
    parser.add_argument("--force", action="store_true", help="已存在也重新抓取")
    args = parser.parse_args(argv)
    try:
        return fetch_all(force=args.force)
    except RuntimeError as exc:
        print(f"[失败] {exc}", file=sys.stderr)
        print("提示：图标资产已随仓库提交，增补图标时才需要外网。", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
