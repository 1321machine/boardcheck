"""BoardCheck 规则引擎（MVP）。

规则是确定性的、可单测的：输入 Project，输出 Finding 列表。
每条规则都带维度（dimension）、严重度与修复建议，便于报告与 Agent 使用。
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Callable

from .eprj3 import Project

__all__ = ["Finding", "Rule", "RULES", "run_rules", "score_findings", "summarize"]

SEVERITY_PENALTY = {"error": 8, "warn": 3, "info": 1}


@dataclass
class Finding:
    rule: str
    severity: str  # error | warn | info
    dimension: str  # electrical | power | manufacturability | supply | document
    title: str
    message: str
    location: str
    refs: list[str] = field(default_factory=list)
    fix: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "rule": self.rule,
            "severity": self.severity,
            "dimension": self.dimension,
            "title": self.title,
            "message": self.message,
            "location": self.location,
            "refs": self.refs,
            "fix": self.fix,
        }


@dataclass
class Rule:
    id: str
    title: str
    dimension: str
    check: Callable[[Project], list[Finding]]
    description: str = ""


def _rule_sch_missing_designator(project: Project) -> list[Finding]:
    out: list[Finding] = []
    for sch in project.schematics:
        for page in sch.pages:
            for comp in page.real_components:
                if not comp.designator:
                    out.append(
                        Finding(
                            rule="SCH-001",
                            severity="error",
                            dimension="document",
                            title="器件缺少位号",
                            message=f"{sch.name}/{page.name} 有一个器件没有 Designator，无法生成 BOM 与贴片坐标。",
                            location=f"{sch.name}/{page.name}",
                            refs=[comp.ident],
                            fix="在原理图属性中补 Designator（如 R1、C2），或让编辑器重新编号。",
                        )
                    )
    return out


def _rule_sch_duplicate_designator(project: Project) -> list[Finding]:
    out: list[Finding] = []
    seen: dict[str, list[str]] = {}
    for sch in project.schematics:
        for page in sch.pages:
            for comp in page.real_components:
                if comp.designator:
                    seen.setdefault(comp.designator, []).append(f"{sch.name}/{page.name}#{comp.ident}")
    for designator, places in sorted(seen.items()):
        if len(places) > 1:
            out.append(
                Finding(
                    rule="SCH-002",
                    severity="error",
                    dimension="document",
                    title="位号重复",
                    message=f"位号 {designator} 在工程中出现 {len(places)} 次。",
                    location=", ".join(places),
                    refs=[designator],
                    fix="按工程范围重新编号，或把重复器件改成独立位号。",
                )
            )
    return out


def _rule_sch_missing_value(project: Project) -> list[Finding]:
    out: list[Finding] = []
    for sch in project.schematics:
        for page in sch.pages:
            for comp in page.real_components:
                if comp.value is None:
                    out.append(
                        Finding(
                            rule="SCH-003",
                            severity="warn",
                            dimension="document",
                            title="器件缺少 Value",
                            message=f"{comp.designator or comp.ident} 没有 Value，BOM 与贴片文件会缺参数。",
                            location=f"{sch.name}/{page.name}",
                            refs=[comp.designator or comp.ident],
                            fix="补 Value（阻容值 / 型号），或确认该器件属于不贴装件。",
                        )
                    )
    return out


def _rule_sch_missing_supplier(project: Project) -> list[Finding]:
    out: list[Finding] = []
    for sch in project.schematics:
        for page in sch.pages:
            for comp in page.real_components:
                if not comp.supplier_part:
                    out.append(
                        Finding(
                            rule="SCH-004",
                            severity="info",
                            dimension="supply",
                            title="器件缺少供应商编号",
                            message=f"{comp.designator or comp.ident} 没有 Supplier Part（立创编号），无法一键下单与查库存。",
                            location=f"{sch.name}/{page.name}",
                            refs=[comp.designator or comp.ident],
                            fix="在器件属性里补 Supplier Part（C 开头编号），或使用带编号的系统库器件。",
                        )
                    )
    return out


def _rule_sch_empty_page(project: Project) -> list[Finding]:
    out: list[Finding] = []
    for sch in project.schematics:
        for page in sch.pages:
            if not page.real_components:
                out.append(
                    Finding(
                        rule="SCH-005",
                        severity="warn",
                        dimension="document",
                        title="图页没有器件",
                        message=f"{sch.name}/{page.name} 上没有放置任何器件，可能是空页或未完成的图页。",
                        location=f"{sch.name}/{page.name}",
                        refs=[],
                        fix="删除空页，或补齐该页电路。",
                    )
                )
    return out


def _rule_no_schematic(project: Project) -> list[Finding]:
    if project.schematics:
        return []
    return [
        Finding(
            rule="SCH-006",
            severity="error",
            dimension="document",
            title="工程没有原理图",
            message="工程里没有 sch/ 目录或没有 .esch2，无法进行原理图级审查。",
            location=str(project.root),
            fix="在工程中新建原理图并保存。",
        )
    ]


def _rule_pcb_no_outline(project: Project) -> list[Finding]:
    out: list[Finding] = []
    for pcb in project.pcbs:
        if pcb.outline_segments == 0:
            out.append(
                Finding(
                    rule="PCB-001",
                    severity="error",
                    dimension="manufacturability",
                    title="PCB 缺少板框",
                    message=f"{pcb.name} 的板框层（layerId 11）没有任何线段，无法出 Gerber 与拼板。",
                    location=pcb.name,
                    fix="在板框层绘制闭合板框，或从结构图导入。",
                )
            )
    return out


def _rule_pcb_no_components(project: Project) -> list[Finding]:
    out: list[Finding] = []
    for pcb in project.pcbs:
        if not pcb.components:
            out.append(
                Finding(
                    rule="PCB-002",
                    severity="warn",
                    dimension="manufacturability",
                    title="PCB 上没有器件",
                    message=f"{pcb.name} 上没有器件实例，可能尚未从原理图导入变更。",
                    location=pcb.name,
                    fix="执行“从原理图导入变更”后再布局。",
                )
            )
    return out


def _rule_no_pcb(project: Project) -> list[Finding]:
    if project.pcbs:
        return []
    return [
        Finding(
            rule="PCB-003",
            severity="warn",
            dimension="manufacturability",
            title="工程没有 PCB",
            message="工程里没有 pcb/ 目录或没有 .epcb2，制造性维度无法审查。",
            location=str(project.root),
            fix="新建 PCB 并保存。",
        )
    ]


def _rule_sch_floating_pin(project: Project) -> list[Finding]:
    """引脚既没接导线，也没标 No-Connect。

    只在"这一页已经开始画线"时检查——刚摆完器件、还没连线的页面不刷屏。
    """
    out: list[Finding] = []
    for sch in project.schematics:
        for page in sch.pages:
            if not page.wires:
                continue
            connected = {p.ident for net in page.nets() for p in net.pins}
            for pin in page.pins:
                if pin.ident in connected or pin.no_connect:
                    continue
                out.append(
                    Finding(
                        rule="SCH-007",
                        severity="warn",
                        dimension="electrical",
                        title="引脚悬空",
                        message=f"{pin.label} 没有连到任何导线，也没有 No-Connect 标记。",
                        location=f"{sch.name}/{page.name}",
                        refs=[pin.label],
                        fix="补连线；若是有意不接，请放置 No-Connect 标记，避免评审与 DRC 误判。",
                    )
                )
    return out


def _rule_sch_single_pin_net(project: Project) -> list[Finding]:
    out: list[Finding] = []
    for sch in project.schematics:
        for page in sch.pages:
            if not page.wires:
                continue
            for net in page.nets():
                if len(net.pins) == 1:
                    pin = net.pins[0]
                    out.append(
                        Finding(
                            rule="SCH-008",
                            severity="warn",
                            dimension="electrical",
                            title="网络只有 1 个引脚",
                            message=f"{net.display} 只连了 {pin.label} 一个引脚，另一头悬空或漏连。",
                            location=f"{sch.name}/{page.name}",
                            refs=[pin.label],
                            fix="补齐网络另一端的连接，或删除这段多余导线。",
                        )
                    )
    return out


def _rule_sch_dangling_wire(project: Project) -> list[Finding]:
    """导线端点既没接引脚，也没接另一段导线 —— 编辑器 DRC 里是 SHOWDANDLING。"""
    out: list[Finding] = []
    for sch in project.schematics:
        for page in sch.pages:
            if not page.wires:
                continue
            counts: dict[tuple[float, float], int] = {}
            for wire in page.wires:
                for x1, y1, x2, y2 in wire.segments:
                    for pt in ((round(x1, 2), round(y1, 2)), (round(x2, 2), round(y2, 2))):
                        counts[pt] = counts.get(pt, 0) + 1
            pin_points = {(round(p.x, 2), round(p.y, 2)) for p in page.pins}
            for wire in page.wires:
                for x1, y1, x2, y2 in wire.segments:
                    for x, y in ((x1, y1), (x2, y2)):
                        pt = (round(x, 2), round(y, 2))
                        if counts.get(pt, 0) > 1 or pt in pin_points:
                            continue
                        out.append(
                            Finding(
                                rule="SCH-009",
                                severity="warn",
                                dimension="electrical",
                                title="导线端点悬空",
                                message=f"坐标 ({x:g}, {y:g}) 的导线端点没有连接任何引脚或其它导线。",
                                location=f"{sch.name}/{page.name}",
                                refs=[wire.ident],
                                fix="补上连接，或删除这段多余导线；有意保留时加网络标签并说明。",
                            )
                        )
    return out


POWER_NET_RE = re.compile(r"(VCC|VDD|VBUS|VBAT|VIN|VOUT|AVDD|DVDD|V\d+V\d*|\d+V\d*)", re.I)
GND_NET_RE = re.compile(r"^(A?GND|GNDA?|DGND|AGND|VSS|0V)$", re.I)


def _is_capacitor(comp) -> bool:
    for tag in getattr(comp, "device_tags", []) or []:
        low = str(tag).lower()
        if "电容" in str(tag) or "capacitor" in low or low.startswith("cap"):
            return True
    return False


def _rule_sch_power_decoupling(project: Project) -> list[Finding]:
    """电源网络必须有"一端接电源、另一端接地"的电容。

    只在工程里存在 GND 网络时才判断——否则无从谈起"去耦到地"。
    """
    out: list[Finding] = []
    for sch in project.schematics:
        for page in sch.pages:
            if not page.wires:
                continue
            nets = page.nets()
            gnd_pin_ids = {
                p.ident for net in nets if net.name and GND_NET_RE.match(net.name) for p in net.pins
            }
            if not gnd_pin_ids:
                continue
            comps = {c.ident: c for c in page.real_components}
            for net in nets:
                if not net.name or not POWER_NET_RE.search(net.name):
                    continue
                if len(net.pins) < 2:
                    continue
                decoupled = False
                for pin in net.pins:
                    comp = comps.get(pin.component)
                    if comp is None or not _is_capacitor(comp):
                        continue
                    if any(p.ident in gnd_pin_ids for p in comp.pins):
                        decoupled = True
                        break
                if not decoupled:
                    out.append(
                        Finding(
                            rule="SCH-010",
                            severity="warn",
                            dimension="power",
                            title="电源网络缺少去耦电容",
                            message=f"{net.name} 网络没有「一端接该网络、另一端接地」的电容。",
                            location=f"{sch.name}/{page.name}",
                            refs=[net.name],
                            fix="在负载附近加去耦电容（如 100nF + 1uF），并确保 return 端真正接到地网络。",
                        )
                    )
    return out


def _rule_pcb_power_trace_width(project: Project) -> list[Finding]:
    """电源网络走线过细：1oz 铜、1A 电流大约需要 20 mil 线宽。"""
    out: list[Finding] = []
    for pcb in project.pcbs:
        thin: dict[str, list[float]] = {}
        for trace in pcb.traces:
            if not trace.net or not trace.width:
                continue
            if not POWER_NET_RE.search(trace.net):
                continue
            if trace.width < 12:
                thin.setdefault(trace.net, []).append(trace.width)
        for net, widths in sorted(thin.items()):
            out.append(
                Finding(
                    rule="PCB-004",
                    severity="warn",
                    dimension="power",
                    title="电源走线偏细",
                    message=f"{net} 网络有 {len(widths)} 段走线宽度 {min(widths):g} mil，低于建议的 12 mil。",
                    location=pcb.name,
                    refs=[net],
                    fix="加宽电源走线或改用铺铜；1oz 铜、1A 电流约需 20 mil。",
                )
            )
    return out


def _rule_pcb_trace_min_width(project: Project) -> list[Finding]:
    """走线宽度低于常规工艺下限（4 mil ≈ 0.1 mm）。"""
    out: list[Finding] = []
    for pcb in project.pcbs:
        too_thin = [t for t in pcb.traces if t.width and t.width < 4]
        if not too_thin:
            continue
        nets = sorted({t.net or "(无网络)" for t in too_thin})
        out.append(
            Finding(
                rule="PCB-005",
                severity="warn",
                dimension="manufacturability",
                title="走线宽度低于工艺下限",
                message=f"{pcb.name} 有 {len(too_thin)} 段走线窄于 4 mil（最小 {min(t.width for t in too_thin):g} mil）。",
                location=pcb.name,
                refs=nets[:5],
                fix="把线宽提到 4 mil 以上，或与板厂确认最小线宽。",
            )
        )
    return out


def _rule_pcb_component_overlap(project: Project) -> list[Finding]:
    """两个器件的焊盘占位矩形相交 —— 基本等于"摆到一起了"。"""
    out: list[Finding] = []
    for pcb in project.pcbs:
        comps = [c for c in pcb.components if c.bbox]
        for i in range(len(comps)):
            for j in range(i + 1, len(comps)):
                a, b = comps[i], comps[j]
                ax1, ay1, ax2, ay2 = a.bbox  # type: ignore[misc]
                bx1, by1, bx2, by2 = b.bbox  # type: ignore[misc]
                overlap_x = min(ax2, bx2) - max(ax1, bx1)
                overlap_y = min(ay2, by2) - max(ay1, by1)
                if overlap_x <= 0 or overlap_y <= 0:
                    continue
                name_a = a.designator or a.ident
                name_b = b.designator or b.ident
                out.append(
                    Finding(
                        rule="PCB-006",
                        severity="error",
                        dimension="manufacturability",
                        title="器件占位重叠",
                        message=f"{name_a} 与 {name_b} 的焊盘占位重叠 {overlap_x:.1f} × {overlap_y:.1f} mil。",
                        location=pcb.name,
                        refs=[name_a, name_b],
                        fix="移开器件或调整布局，重叠会导致贴片无法放置。",
                    )
                )
    return out


RULES: list[Rule] = [
    Rule("SCH-001", "器件缺少位号", "document", _rule_sch_missing_designator, "Designator 为空会导致 BOM/贴片文件缺项"),
    Rule("SCH-002", "位号重复", "document", _rule_sch_duplicate_designator, "同一位号出现多次会导致 BOM 合并错误"),
    Rule("SCH-003", "器件缺少 Value", "document", _rule_sch_missing_value, "阻容/型号缺失影响 BOM 与可读性"),
    Rule("SCH-004", "器件缺少供应商编号", "supply", _rule_sch_missing_supplier, "缺少立创编号无法查库存与下单"),
    Rule("SCH-005", "图页没有器件", "document", _rule_sch_empty_page, "空图页通常意味着未完成"),
    Rule("SCH-006", "工程没有原理图", "document", _rule_no_schematic, "没有原理图无法审查"),
    Rule("SCH-007", "引脚悬空", "electrical", _rule_sch_floating_pin, "引脚未连线且未标 No-Connect"),
    Rule("SCH-008", "网络只有 1 个引脚", "electrical", _rule_sch_single_pin_net, "单端网络通常是漏连"),
    Rule("SCH-009", "导线端点悬空", "electrical", _rule_sch_dangling_wire, "导线端点未接引脚或其它导线（对应 DRC 的 SHOWDANDLING）"),
    Rule("SCH-010", "电源网络缺少去耦电容", "power", _rule_sch_power_decoupling, "电源网络需要一端接电源、一端接地的电容"),
    Rule("PCB-001", "PCB 缺少板框", "manufacturability", _rule_pcb_no_outline, "板框缺失无法出 Gerber"),
    Rule("PCB-002", "PCB 上没有器件", "manufacturability", _rule_pcb_no_components, "未导入变更"),
    Rule("PCB-003", "工程没有 PCB", "manufacturability", _rule_no_pcb, "缺少 PCB 文档"),
    Rule("PCB-004", "电源走线偏细", "power", _rule_pcb_power_trace_width, "电源网络线宽低于建议值"),
    Rule("PCB-005", "走线宽度低于工艺下限", "manufacturability", _rule_pcb_trace_min_width, "线宽小于 4 mil"),
    Rule("PCB-006", "器件占位重叠", "manufacturability", _rule_pcb_component_overlap, "两个器件的焊盘占位相交"),
]


def run_rules(project: Project, only: set[str] | None = None) -> list[Finding]:
    findings: list[Finding] = []
    for rule in RULES:
        if only and rule.id not in only:
            continue
        try:
            findings.extend(rule.check(project))
        except Exception as exc:  # 单条规则失败不应中断整次审查
            findings.append(
                Finding(
                    rule=rule.id,
                    severity="warn",
                    dimension=rule.dimension,
                    title=f"规则执行失败：{rule.title}",
                    message=f"{type(exc).__name__}: {exc}",
                    location=str(project.root),
                    fix="请把该工程反馈给 BoardCheck 维护者。",
                )
            )
    order = {"error": 0, "warn": 1, "info": 2}
    findings.sort(key=lambda f: (order.get(f.severity, 9), f.rule))
    return findings


def score_findings(findings: list[Finding]) -> int:
    score = 100
    for f in findings:
        score -= SEVERITY_PENALTY.get(f.severity, 1)
    return max(0, score)


def summarize(findings: list[Finding]) -> dict[str, Any]:
    by_sev = {"error": 0, "warn": 0, "info": 0}
    by_dim: dict[str, int] = {}
    for f in findings:
        by_sev[f.severity] = by_sev.get(f.severity, 0) + 1
        by_dim[f.dimension] = by_dim.get(f.dimension, 0) + 1
    return {"bySeverity": by_sev, "byDimension": by_dim, "total": len(findings)}