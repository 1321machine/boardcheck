"""BoardCheck 测试：用真实 .eprj3 夹具验证解析与规则。"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from boardcheck.eprj3 import Record, load_project, parse_source_file
from boardcheck.report import build_report, to_brief, to_html, to_markdown
from boardcheck.rules import RULES, run_rules, score_findings

FIXTURE_ROOT = Path(__file__).parent / "fixtures"


def _index(name: str) -> Path:
    """夹具索引文件名大小写由编辑器决定（Windows 不敏感、Linux 敏感），按目录 glob 解析。"""
    return next((FIXTURE_ROOT / name).glob("*.eprj3"))

FIXTURE = _index("BoardCheckFixture")
BADBOARD = _index("BadBoard")
GOODBOARD = _index("GoodBoard")
NETBOARD = _index("NetBoard")
ROTBOARD = _index("RotBoard")
POWERBOARD = _index("PowerBoard")
TRACEBOARD = _index("TraceBoard")


class TestRecord(unittest.TestCase):
    def test_parse_line(self) -> None:
        rec = Record.from_line('{"type":"COMPONENT","ticket":7,"id":"e1"}||{"x":1,"y":2,"partId":"p1"}|')
        assert rec is not None
        self.assertEqual(rec.type, "COMPONENT")
        self.assertEqual(rec.id, "e1")
        self.assertEqual(rec.ticket, 7)
        self.assertEqual(rec.body["partId"], "p1")

    def test_reject_garbage(self) -> None:
        self.assertIsNone(Record.from_line("not a record"))
        self.assertIsNone(Record.from_line(""))


class TestProject(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.project = load_project(FIXTURE)

    def test_project_meta(self) -> None:
        self.assertEqual(self.project.name, "BoardCheckFixture")
        self.assertEqual(self.project.index.get("format"), "folder")
        self.assertEqual([s.name for s in self.project.schematics], ["Schematic1", "Schematic2"])
        self.assertEqual([b.name for b in self.project.pcbs], ["pcb1", "pcb1_1"])

    def test_pages_have_sheet_symbol_only(self) -> None:
        pages = [p for s in self.project.schematics for p in s.pages]
        self.assertEqual(len(pages), 2)
        for page in pages:
            self.assertEqual(len(page.components), 1, page.name)
            self.assertEqual(len(page.real_components), 0, page.name)
            self.assertTrue(page.components[0].is_sheet_symbol)

    def test_source_documents(self) -> None:
        docs = parse_source_file(FIXTURE.parent / "sch" / "Schematic1" / "p1.esch2")
        types = [d.doc_type for d in docs]
        self.assertIn("SCH_PAGE", types)
        self.assertIn("SYMBOL", types)

    def test_stats(self) -> None:
        stats = self.project.stats()
        self.assertEqual(stats["pages"], 2)
        self.assertEqual(stats["schematicComponents"], 0)
        self.assertEqual(stats["pcbComponents"], 0)


class TestRules(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.project = load_project(FIXTURE)
        cls.findings = run_rules(cls.project)

    def test_rule_registry(self) -> None:
        ids = [r.id for r in RULES]
        self.assertEqual(len(ids), len(set(ids)), "规则 id 必须唯一")
        self.assertGreaterEqual(len(ids), 5)

    def test_empty_fixture_findings(self) -> None:
        got = sorted({f.rule for f in self.findings})
        # 空工程：两页无器件 + 两块 PCB 无板框/无器件
        self.assertEqual(got, ["PCB-001", "PCB-002", "SCH-005"])
        self.assertEqual(len(self.findings), 6)

    def test_score_monotonic(self) -> None:
        self.assertEqual(score_findings([]), 100)
        self.assertLess(score_findings(self.findings), 100)


class TestBadBoard(unittest.TestCase):
    """案例 2：问题板 —— 重复位号 + 空图页 + 空 PCB。"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.project = load_project(BADBOARD)
        cls.components = [c for s in cls.project.schematics for p in s.pages for c in p.real_components]
        cls.findings = run_rules(cls.project)

    def test_components(self) -> None:
        self.assertEqual(len(self.components), 2)
        self.assertEqual(sorted(c.designator or "" for c in self.components), ["R1", "R1"])

    def test_device_attribute_fallback(self) -> None:
        """器件 ATTR 为空时应回退到 DEVICE 文档的 attributes。"""
        resistor = next(c for c in self.components if c.device_attrs)
        self.assertTrue(resistor.value, "Value 应能从 DEVICE 回退解析")
        self.assertEqual(resistor.supplier_part, "C21190")
        self.assertEqual(resistor.manufacturer_part, "0603WAF1001T5E")

    def test_expected_findings(self) -> None:
        got = sorted(f.rule for f in self.findings)
        self.assertEqual(got, ["PCB-001", "PCB-001", "PCB-002", "PCB-002", "SCH-002", "SCH-005"])
        self.assertEqual(score_findings(self.findings), 67)

    def test_duplicate_designator_detail(self) -> None:
        dup = next(f for f in self.findings if f.rule == "SCH-002")
        self.assertIn("R1", dup.message)
        self.assertEqual(dup.severity, "error")


class TestGoodBoard(unittest.TestCase):
    """案例 3：正常板 —— 位号唯一、值可解析、有板框、PCB 已导入器件。"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.project = load_project(GOODBOARD)
        cls.findings = run_rules(cls.project)

    def test_components(self) -> None:
        comps = [c for s in self.project.schematics for p in s.pages for c in p.real_components]
        self.assertEqual(sorted(c.designator for c in comps), ["C1", "R1", "R2"])
        for comp in comps:
            self.assertTrue(comp.value, f"{comp.designator} 的 Value 应可解析")
            self.assertTrue(comp.supplier_part, f"{comp.designator} 的 Supplier Part 应可解析")

    def test_pcb(self) -> None:
        self.assertEqual(len(self.project.pcbs), 1)
        pcb = self.project.pcbs[0]
        self.assertGreaterEqual(pcb.outline_segments, 1)
        self.assertEqual(len(pcb.components), 3)

    def test_clean_score(self) -> None:
        self.assertEqual(self.findings, [])
        self.assertEqual(score_findings(self.findings), 100)


class TestNetlist(unittest.TestCase):
    """案例 4：网表级检查 —— 悬空引脚 + 单引脚网络。"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.project = load_project(NETBOARD)
        cls.page = cls.project.schematics[0].pages[0]
        cls.nets = cls.page.nets()
        cls.findings = run_rules(cls.project)

    def test_pin_geometry(self) -> None:
        r1 = [c for c in self.page.real_components if c.designator == "R1"][0]
        xs = sorted(round(p.x) for p in r1.pins)
        self.assertEqual(xs, [280, 320])
        self.assertTrue(all(round(p.y) == 600 for p in r1.pins))

    def test_wires_and_nets(self) -> None:
        self.assertEqual(len(self.page.wires), 3)
        named = {n.name: n for n in self.nets if n.name}
        self.assertEqual(sorted(named), ["VIN", "VOUT"])
        self.assertEqual(len(named["VIN"].pins), 2)
        self.assertEqual(len(named["VOUT"].pins), 2)

    def test_netlist_findings(self) -> None:
        by_rule = sorted(f.rule for f in self.findings)
        self.assertEqual(by_rule, ["SCH-007", "SCH-008", "SCH-009"])
        self.assertEqual(score_findings(self.findings), 91)

    def test_dangling_wire(self) -> None:
        dangling = next(f for f in self.findings if f.rule == "SCH-009")
        self.assertIn("导线端点", dangling.message)

    def test_floating_pin_is_the_cap_pin(self) -> None:
        floating = next(f for f in self.findings if f.rule == "SCH-007")
        self.assertIn("C1", floating.message)

    def test_single_pin_net_is_r1(self) -> None:
        single = next(f for f in self.findings if f.rule == "SCH-008")
        self.assertIn("R1", single.message)


class TestRotatedPins(unittest.TestCase):
    """案例 5：器件旋转 0/90/180/270 时，引脚绝对坐标必须与编辑器一致。

    期望值来自 lceda-pro `sch_SourcePin.getGeometry`（放置时用了 API rotation 90/180/270）。
    """

    @classmethod
    def setUpClass(cls) -> None:
        cls.project = load_project(ROTBOARD)
        cls.by_des = {
            c.designator: [(p.number, round(p.x, 1), round(p.y, 1)) for p in c.pins]
            for s in cls.project.schematics
            for p in s.pages
            for c in s.pages[0].real_components
        }

    def test_pin_numbers_are_readable(self) -> None:
        self.assertEqual(self.by_des["R1"], [("2", 320.0, 600.0), ("1", 280.0, 600.0)])

    def test_rotation_90(self) -> None:
        self.assertEqual(self.by_des["R3"], [("2", 700.0, 420.0), ("1", 700.0, 380.0)])

    def test_rotation_180(self) -> None:
        self.assertEqual(self.by_des["R4"], [("2", 780.0, 400.0), ("1", 820.0, 400.0)])

    def test_rotation_270(self) -> None:
        self.assertEqual(self.by_des["R5"], [("2", 900.0, 380.0), ("1", 900.0, 420.0)])

    def test_rotated_parts_reported_as_floating(self) -> None:
        findings = run_rules(self.project)
        floating = [f for f in findings if f.rule == "SCH-007"]
        self.assertEqual(len(floating), 6, "R3/R4/R5 共 6 个引脚未连接")
        self.assertTrue(all("R3" in f.message or "R4" in f.message or "R5" in f.message for f in floating))


class TestPowerDecoupling(unittest.TestCase):
    """案例 6：电源维度 —— VCC 有去耦电容，VDD 没有。"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.project = load_project(POWERBOARD)
        cls.page = cls.project.schematics[0].pages[0]
        cls.findings = run_rules(cls.project)

    def test_nets(self) -> None:
        nets = {n.name: n for n in self.page.nets() if n.name}
        self.assertEqual(sorted(nets), ["GND", "VCC", "VDD"])
        self.assertEqual(len(nets["VCC"].pins), 2)
        self.assertEqual(len(nets["GND"].pins), 2)

    def test_device_tags_parsed(self) -> None:
        cap = next(c for c in self.page.real_components if c.designator == "C1")
        self.assertTrue(any("电容" in t for t in cap.device_tags), cap.device_tags)

    def test_only_vdd_missing_decoupling(self) -> None:
        power = [f for f in self.findings if f.rule == "SCH-010"]
        self.assertEqual(len(power), 1)
        self.assertIn("VDD", power[0].message)
        self.assertEqual(power[0].dimension, "power")

    def test_score(self) -> None:
        self.assertEqual(len(self.findings), 1)
        self.assertEqual(score_findings(self.findings), 97)


class TestPcbTraceRules(unittest.TestCase):
    """案例 7：PCB 侧 —— 电源走线偏细、线宽低于工艺下限。"""

    @classmethod
    def setUpClass(cls) -> None:
        cls.project = load_project(TRACEBOARD)
        cls.pcb = cls.project.pcbs[0]
        cls.findings = run_rules(cls.project)

    def test_traces_parsed(self) -> None:
        self.assertEqual(len(self.pcb.traces), 4)
        widths = sorted(t.width for t in self.pcb.traces)
        self.assertEqual(widths, [3, 6, 6, 20])

    def test_power_trace_rule(self) -> None:
        power = [f for f in self.findings if f.rule == "PCB-004"]
        self.assertEqual(len(power), 1)
        self.assertIn("VCC", power[0].message)
        self.assertIn("6", power[0].message)
        self.assertEqual(power[0].dimension, "power")

    def test_min_width_rule(self) -> None:
        thin = [f for f in self.findings if f.rule == "PCB-005"]
        self.assertEqual(len(thin), 1)
        self.assertIn("3", thin[0].message)

    def test_component_bboxes(self) -> None:
        boxes = {c.designator: c.bbox for c in self.pcb.components if c.bbox}
        self.assertEqual(sorted(boxes), ["C1", "R1", "R2"])
        for box in boxes.values():
            x1, y1, x2, y2 = box
            self.assertLess(x1, x2)
            self.assertLess(y1, y2)

    def test_overlap_rule(self) -> None:
        overlap = [f for f in self.findings if f.rule == "PCB-006"]
        self.assertEqual(len(overlap), 1)
        self.assertIn("C1", overlap[0].message)
        self.assertIn("R1", overlap[0].message)
        self.assertEqual(overlap[0].severity, "error")

    def test_score(self) -> None:
        self.assertEqual(sorted(f.rule for f in self.findings), ["PCB-004", "PCB-005", "PCB-006"])
        self.assertEqual(score_findings(self.findings), 86)


class TestReport(unittest.TestCase):
    def test_json_roundtrip(self) -> None:
        project = load_project(FIXTURE)
        report = build_report(project, run_rules(project))
        text = json.dumps(report, ensure_ascii=False)
        again = json.loads(text)
        self.assertEqual(again["project"]["name"], "BoardCheckFixture")
        self.assertIn("findings", again)

    def test_markdown(self) -> None:
        project = load_project(FIXTURE)
        report = build_report(project, run_rules(project))
        md = to_markdown(report)
        self.assertIn("BoardCheck 审查报告", md)
        self.assertIn("总分", md)

    def test_brief(self) -> None:
        project = load_project(TRACEBOARD)
        brief = to_brief(build_report(project, run_rules(project)))
        self.assertIn("86/100", brief)
        self.assertIn("必须先改", brief)
        self.assertIn("器件占位重叠", brief)

    def test_brief_clean(self) -> None:
        project = load_project(GOODBOARD)
        brief = to_brief(build_report(project, run_rules(project)))
        self.assertIn("审查通过", brief)

    def test_html(self) -> None:
        project = load_project(BADBOARD)
        report = build_report(project, run_rules(project))
        out = to_html(report)
        self.assertIn("<!DOCTYPE html>", out)
        self.assertIn("BadBoard", out)
        self.assertIn("SCH-002", out)


if __name__ == "__main__":
    unittest.main()