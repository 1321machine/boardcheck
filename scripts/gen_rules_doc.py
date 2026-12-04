"""从规则注册表生成 docs/rules.md，避免文档与实现漂移。

    python scripts/gen_rules_doc.py
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from boardcheck.rules import RULES, SEVERITY_PENALTY  # noqa: E402

DIMENSION_NAMES = {
    "electrical": "电气",
    "power": "电源",
    "manufacturability": "可制造",
    "supply": "采购",
    "document": "文档",
}


def main() -> int:
    lines = [
        "# 规则清单",
        "",
        "> 本文件由 `scripts/gen_rules_doc.py` 从 `boardcheck/rules.py` 的注册表生成，请勿手改。",
        "",
        f"当前共 **{len(RULES)} 条**规则。评分从 100 起扣："
        f"error −{SEVERITY_PENALTY['error']}、warn −{SEVERITY_PENALTY['warn']}、info −{SEVERITY_PENALTY['info']}，最低 0 分。",
        "",
        "| 规则 | 标题 | 维度 | 说明 |",
        "| --- | --- | --- | --- |",
    ]
    order = {"electrical": 0, "power": 1, "manufacturability": 2, "document": 3, "supply": 4}
    for rule in sorted(RULES, key=lambda r: (order.get(r.dimension, 9), r.id)):
        lines.append(
            f"| `{rule.id}` | {rule.title} | {DIMENSION_NAMES.get(rule.dimension, rule.dimension)} | {rule.description} |"
        )

    by_dim: dict[str, int] = {}
    for rule in RULES:
        by_dim[rule.dimension] = by_dim.get(rule.dimension, 0) + 1

    lines += ["", "## 维度分布", "", "| 维度 | 规则数 |", "| --- | --- |"]
    for dim, count in sorted(by_dim.items(), key=lambda kv: order.get(kv[0], 9)):
        lines.append(f"| {DIMENSION_NAMES.get(dim, dim)} | {count} |")

    lines += [
        "",
        "## 贡献一条规则",
        "",
        "```python",
        'def _rule_sch_xxx(project): ...',
        'Rule("SCH-011", "标题", "electrical", _rule_sch_xxx, "一句话说明")',
        "```",
        "",
        "加进 `RULES` 后会同时出现在 CLI、MCP、报告与 CI 中，无需改动其它模块。",
        "",
    ]

    out = REPO / "docs" / "rules.md"
    out.write_text("\n".join(lines), encoding="utf-8")
    print(f"wrote {out} ({len(RULES)} rules)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())