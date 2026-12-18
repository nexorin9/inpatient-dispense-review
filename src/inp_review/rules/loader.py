"""规则包加载器：从 rulepack/*.yaml 载入、版本化、可回滚上一版本。

- 载入失败显式报错（不静默用空规则包继续跑）。
- 每条规则 basis 必须非空（缺依据 → 载入失败）。
- 机构确认状态（R16）：未确认包可被装载作「参考」，但 confirmed=False，
  上层据此只产待确认条目、不产阻断结论；确认状态由院内药事会落 YAML 后重装载。
"""

from __future__ import annotations

from pathlib import Path

import yaml

from .pack import Rule, RulePack

DEFAULT_PACK_DIR = Path(__file__).parent / "rulepack"


class RulePackError(Exception):
    """规则包载入失败（显式报错，不降级成空包）。"""


def load_pack(path: str | Path) -> RulePack:
    """从单个 YAML 文件装载规则包。"""

    target = Path(path)
    if not target.exists():
        raise RulePackError(f"规则包文件不存在：{target}")
    try:
        data = yaml.safe_load(target.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001 - YAML 解析错误统一抛 RulePackError
        raise RulePackError(f"规则包 YAML 解析失败：{target.name}：{exc}") from exc
    if not isinstance(data, dict) or "rules" not in data:
        raise RulePackError(f"规则包结构错误（缺 rules）：{target.name}")
    try:
        rules = tuple(Rule.from_mapping(r) for r in data["rules"])
    except Exception as exc:  # noqa: BLE001
        raise RulePackError(f"规则条目构造失败：{target.name}：{exc}") from exc
    pack = RulePack(
        version=str(data.get("version", "0")),
        rules=rules,
        institution_confirmed=bool(data.get("institution_confirmed", False)),
    )
    try:
        pack.assert_basis_complete()
    except ValueError as exc:
        raise RulePackError(f"规则包依据校验失败：{target.name}：{exc}") from exc
    return pack


def list_versions(pack_dir: str | Path = DEFAULT_PACK_DIR) -> list[str]:
    """按文件名顺序列出可用版本（字典序；语义化版本用 v1/v2/v10 请注意补零）。"""

    directory = Path(pack_dir)
    if not directory.exists():
        return []
    return sorted(p.stem for p in directory.glob("rules-*.yaml"))


def load_latest(pack_dir: str | Path = DEFAULT_PACK_DIR) -> RulePack:
    versions = list_versions(pack_dir)
    if not versions:
        raise RulePackError(f"规则包目录没有 rules-*.yaml：{pack_dir}")
    return load_pack(Path(pack_dir) / f"{versions[-1]}.yaml")


def load_previous(pack_dir: str | Path = DEFAULT_PACK_DIR, current: str | None = None) -> RulePack:
    """回滚上一版本：当前版本之前的一个；找不到则显式报错，不静默用最新版。"""

    versions = list_versions(pack_dir)
    cur = current or (versions[-1] if versions else "")
    if cur not in versions:
        raise RulePackError(f"当前版本 {cur} 不在可用版本 {versions} 中")
    idx = versions.index(cur)
    if idx == 0:
        raise RulePackError(f"当前版本 {cur} 已是首个版本，无上一版本可回滚")
    return load_pack(Path(pack_dir) / f"{versions[idx - 1]}.yaml")


def with_confirmation(pack: RulePack, confirmed: bool = True) -> RulePack:
    """院内确认状态切换（供测试与药事会确认后装载；不改磁盘 YAML）。"""

    rules = tuple(
        Rule(
            id=r.id, name=r.name, basis=r.basis, operator=r.operator,
            decidable=r.decidable, severity=r.severity,
            institution_confirmed=confirmed, estimated=r.estimated,
        )
        for r in pack.rules
    )
    return RulePack(version=pack.version, rules=rules, institution_confirmed=confirmed)
