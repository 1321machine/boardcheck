"""审查报告输出：JSON（给 Agent/CI）与 Markdown（给人看）。"""

from __future__ import annotations

import datetime as _dt
from typing import Any

from .eprj3 import Project
from .rules import Finding, score_findings, summarize

__all__ = ["build_report", "to_markdown", "TOOL_VERSION"]

TOOL_VERSION = "0.1.0"


def build_report(project: Project, findings: list[Finding]) -> dict[str, Any]:
    return {
        "tool": {"name": "boardcheck", "version": TOOL_VERSION},
        "generatedAt": _dt.datetime.now().astimezone().isoformat(timespec="seconds"),
        "project": project.stats(),
        "score": score_findings(findings),
        "summary": summarize(findings),
        "findings": [f.to_dict() for f in findings],
    }


def to_markdown(report: dict[str, Any]) -> str:
    p = report["project"]
    s = report["summary"]
    lines: list[str] = []
    lines.append(f"# BoardCheck 审查报告 · {p['name']}")
    lines.append("")
    lines.append(f"- 生成时间：{report['generatedAt']}")
    lines.append(f"- 工程路径：`{p['root']}`")
    lines.append(f"- 原理图 {len(p['schematics'])} 张 / 图页 {p['pages']} 页 / 器件 {p['schematicComponents']} 个")
    lines.append(f"- PCB {len(p['pcbs'])} 块 / 器件 {p['pcbComponents']} 个")
    lines.append("")
    lines.append(f"## 总分：{report['score']} / 100")
    lines.append("")
    lines.append(f"问题合计 {s['total']}：error {s['bySeverity'].get('error', 0)} / warn {s['bySeverity'].get('warn', 0)} / info {s['bySeverity'].get('info', 0)}")
    lines.append("")
    if not report["findings"]:
        lines.append("没有发现问题。")
        return "\n".join(lines) + "\n"

    lines.append("| 规则 | 级别 | 维度 | 位置 | 问题 | 建议 |")
    lines.append("| --- | --- | --- | --- | --- | --- |")
    for f in report["findings"]:
        msg = f["message"].replace("|", "\\|")
        fix = (f.get("fix") or "").replace("|", "\\|")
        lines.append(f"| {f['rule']} | {f['severity']} | {f['dimension']} | {f['location']} | {msg} | {fix} |")
    lines.append("")
    return "\n".join(lines) + "\n"