"""自动修复测试：在临时副本上跑，不污染夹具。"""

from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path

from boardcheck.eprj3 import Record, load_project, parse_source_file
from boardcheck.fixers import apply_fixes, find_dangling_wires, find_floating_pins, plan_fixes
from boardcheck.report import build_report
from boardcheck.rules import run_rules

NETBOARD = Path(__file__).parent / "fixtures" / "NetBoard" / "netboard.eprj3"


class TestFixers(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="boardcheck-fix-"))
        self.project_dir = self.tmp / "NetBoard"
        shutil.copytree(NETBOARD.parent, self.project_dir)
        self.index = self.project_dir / "netboard.eprj3"

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_detect_issues(self) -> None:
        project = load_project(self.index)
        page = project.schematics[0].pages[0]
        self.assertEqual(len(find_dangling_wires(page)), 1)
        self.assertEqual(len(find_floating_pins(page)), 1)

    def test_dry_run_does_not_touch_file(self) -> None:
        project = load_project(self.index)
        source = project.schematics[0].pages[0].source
        before = source.read_text(encoding="utf-8")
        plan_fixes(project)
        self.assertEqual(source.read_text(encoding="utf-8"), before)

    def test_apply_fixes_reaches_100(self) -> None:
        project = load_project(self.index)
        before = build_report(project, run_rules(project))
        self.assertEqual(before["score"], 91)

        changes = plan_fixes(project)
        self.assertEqual(len(changes), 2)
        apply_fixes(changes)

        after_project = load_project(self.index)
        after = build_report(after_project, run_rules(after_project))
        self.assertEqual(after["findings"], [])
        self.assertEqual(after["score"], 100)

    def test_backup_created(self) -> None:
        project = load_project(self.index)
        changes = plan_fixes(project)
        result = apply_fixes(changes)
        self.assertTrue(result["files"])
        backups = list(self.project_dir.rglob("*.esch2.bak"))
        self.assertEqual(len(backups), 1)

    def test_added_records_are_valid_and_unique(self) -> None:
        project = load_project(self.index)
        changes = plan_fixes(project)
        apply_fixes(changes)
        source = project.schematics[0].pages[0].source
        docs = parse_source_file(source)
        # .eprj3 的 id 只在"文档内"唯一，跨文档会重复，所以按文档校验
        for doc in docs:
            ids = [str(r.id) for r in doc.records if r.id]
            self.assertEqual(len(ids), len(set(ids)), f"{doc.doc_type} 文档内 id 必须唯一")

        nc = [
            r
            for doc in docs
            for r in doc.records
            if r.type == "ATTR" and r.body.get("key") == "NO_CONNECT"
        ]
        self.assertEqual(len(nc), 2)
        self.assertEqual(len({str(r.id) for r in nc}), 2, "新增记录 id 必须唯一")
        self.assertTrue(all(r.body.get("value") == "yes" for r in nc))

    def test_fix_is_idempotent(self) -> None:
        project = load_project(self.index)
        apply_fixes(plan_fixes(project))
        again = plan_fixes(load_project(self.index))
        self.assertEqual(again, [])


if __name__ == "__main__":
    unittest.main()