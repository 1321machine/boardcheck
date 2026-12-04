"""BoardCheck 测试：用真实 .eprj3 夹具验证解析与规则。"""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from boardcheck.eprj3 import Record, load_project, parse_source_file
from boardcheck.report import build_report, to_markdown
from boardcheck.rules import RULES, run_rules, score_findings

FIXTURE = Path(__file__).parent / "fixtures" / "BoardCheckFixture" / "BoardCheckFixture.eprj3"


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


if __name__ == "__main__":
    unittest.main()