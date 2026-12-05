"""审查报告输出：JSON（给 Agent/CI）、Markdown（给人看）与 HTML（可直接分享）。"""

from __future__ import annotations

import datetime as _dt
import html
from typing import Any

from .eprj3 import Project
from .rules import Finding, score_findings, summarize

__all__ = ["build_report", "to_markdown", "to_html", "to_brief", "diff_reports", "to_diff_markdown", "TOOL_VERSION"]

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


_SEV_COLOR = {"error": "#d93025", "warn": "#b06000", "info": "#1a73e8"}


def to_html(report: dict[str, Any]) -> str:
    p = report["project"]
    s = report["summary"]
    score = report["score"]
    color = "#1e8e3e" if score >= 90 else ("#b06000" if score >= 70 else "#d93025")

    rows: list[str] = []
    for f in report["findings"]:
        sev = f["severity"]
        rows.append(
            "<tr>"
            f"<td><code>{html.escape(f['rule'])}</code></td>"
            f"<td><span class='sev' style='color:{_SEV_COLOR.get(sev, '#333')}'>{html.escape(sev)}</span></td>"
            f"<td>{html.escape(f['dimension'])}</td>"
            f"<td>{html.escape(f['location'])}</td>"
            f"<td>{html.escape(f['message'])}</td>"
            f"<td>{html.escape(f.get('fix') or '')}</td>"
            "</tr>"
        )
    body_rows = "\n".join(rows) or "<tr><td colspan='6'>没有发现问题。</td></tr>"

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>BoardCheck 审查报告 · {html.escape(p['name'])}</title>
<style>
  body {{ font-family: -apple-system, "Segoe UI", "Microsoft YaHei", sans-serif; margin: 32px; color: #222; }}
  h1 {{ font-size: 22px; margin: 0 0 4px; }}
  .meta {{ color: #666; font-size: 13px; margin-bottom: 20px; }}
  .score {{ display: inline-block; font-size: 40px; font-weight: 700; color: {color}; }}
  .cards {{ display: flex; gap: 16px; margin: 16px 0 24px; }}
  .card {{ border: 1px solid #e3e3e3; border-radius: 8px; padding: 12px 18px; min-width: 110px; }}
  .card b {{ display: block; font-size: 22px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13px; }}
  th, td {{ border-bottom: 1px solid #eee; padding: 8px 10px; text-align: left; vertical-align: top; }}
  th {{ background: #fafafa; font-weight: 600; }}
  code {{ background: #f4f4f4; padding: 1px 5px; border-radius: 4px; }}
</style>
</head>
<body>
<h1>BoardCheck 审查报告 · {html.escape(p['name'])}</h1>
<div class="meta">生成时间 {html.escape(report['generatedAt'])} · 工程 <code>{html.escape(p['root'])}</code></div>
<div class="score">{score}<span style="font-size:16px;color:#888"> / 100</span></div>
<div class="cards">
  <div class="card">原理图<b>{len(p['schematics'])}</b></div>
  <div class="card">图页<b>{p['pages']}</b></div>
  <div class="card">器件<b>{p['schematicComponents']}</b></div>
  <div class="card">PCB<b>{len(p['pcbs'])}</b></div>
  <div class="card">error<b>{s['bySeverity'].get('error', 0)}</b></div>
  <div class="card">warn<b>{s['bySeverity'].get('warn', 0)}</b></div>
  <div class="card">info<b>{s['bySeverity'].get('info', 0)}</b></div>
</div>
<table>
<thead><tr><th>规则</th><th>级别</th><th>维度</th><th>位置</th><th>问题</th><th>建议</th></tr></thead>
<tbody>
{body_rows}
</tbody>
</table>
</body>
</html>
"""
def _finding_key(f: dict[str, Any]) -> tuple:
    return (f["rule"], f["location"], tuple(f.get("refs") or []))


def diff_reports(before: dict[str, Any], after: dict[str, Any]) -> dict[str, Any]:
    """比较两份报告：修复了哪些、新引入了哪些、分数变化。"""
    old = {_finding_key(f): f for f in before.get("findings", [])}
    new = {_finding_key(f): f for f in after.get("findings", [])}
    resolved = [old[k] for k in old.keys() - new.keys()]
    introduced = [new[k] for k in new.keys() - old.keys()]
    return {
        "before": {"name": before.get("project", {}).get("name"), "score": before.get("score"), "total": len(old)},
        "after": {"name": after.get("project", {}).get("name"), "score": after.get("score"), "total": len(new)},
        "scoreDelta": (after.get("score") or 0) - (before.get("score") or 0),
        "resolved": resolved,
        "introduced": introduced,
        "unchanged": [new[k] for k in new.keys() & old.keys()],
    }


def to_diff_markdown(diff: dict[str, Any]) -> str:
    b, a = diff["before"], diff["after"]
    lines = [
        f"# 改版对比：{b['name']} → {a['name']}",
        "",
        f"- 评分：{b['score']} → {a['score']}（{diff['scoreDelta']:+d}）",
        f"- 问题数：{b['total']} → {a['total']}",
        f"- 已修复 {len(diff['resolved'])} 条 / 新引入 {len(diff['introduced'])} 条 / 未变化 {len(diff['unchanged'])} 条",
        "",
    ]
    if diff["resolved"]:
        lines.append("## 已修复")
        lines.append("")
        lines += [f"- [{f['severity']}] {f['rule']} @ {f['location']}：{f['message']}" for f in diff["resolved"]]
        lines.append("")
    if diff["introduced"]:
        lines.append("## 新引入")
        lines.append("")
        lines += [f"- [{f['severity']}] {f['rule']} @ {f['location']}：{f['message']}" for f in diff["introduced"]]
        lines.append("")
    if not diff["resolved"] and not diff["introduced"]:
        lines.append("两份报告的规则命中完全一致。")
        lines.append("")
    return "\n".join(lines)

def to_brief(report: dict[str, Any]) -> str:
    """给 AI / 人快速阅读的"审查简报"：结论、优先级、建议动作。

    比完整报告短，适合直接塞进模型上下文或回复给用户。
    """
    p = report["project"]
    findings = report.get("findings", [])
    score = report.get("score")

    if not findings:
        return (
            f"工程 {p['name']} 审查通过（{score}/100）：未发现规则级问题，"
            f"可以进入 DRC、Gerber 与人工复核。"
        )

    rank = {"error": 0, "warn": 1, "info": 2}
    ordered = sorted(findings, key=lambda f: (rank[f["severity"]], f["rule"]))
    errors = [f for f in ordered if f["severity"] == "error"]
    warns = [f for f in ordered if f["severity"] == "warn"]

    lines = [f"工程 {p['name']}：{score}/100，{len(findings)} 条问题（error {len(errors)} / warn {len(warns)}）。", ""]

    if errors:
        lines.append("必须先改（error）：")
        for f in errors[:5]:
            lines.append(f"- {f['title']} @ {f['location']}：{f['message']}")
        lines.append("")

    if warns:
        lines.append("建议改（warn）：")
        for f in warns[:5]:
            lines.append(f"- {f['title']} @ {f['location']}：{f['message']}")
        lines.append("")

    lines.append("下一步建议：")
    lines.append("1. 先处理 error 级问题（会直接导致无法制造或贴装）。")
    lines.append("2. 再按维度处理 warn：电源 → 可制造 → 文档/采购。")
    lines.append("3. 机械性问题可直接 `boardcheck fix --apply`，改完重跑本简报确认分数回升。")
    return "\n".join(lines)