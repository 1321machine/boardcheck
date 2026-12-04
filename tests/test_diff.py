"""改版对比（diff）测试。"""

from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path

from boardcheck.eprj3 import load_project
from boardcheck.fixers import apply_fixes, plan_fixes
from boardcheck.report import build_report, diff_reports, to_diff_markdown
from boardcheck.rules import run_rules

FIXTURE_ROOT = Path(__file__).parent / "fixtures"


def _index(name: str) -> Path:
    """夹具索引文件名大小写由编辑器决定（Windows 不敏感、Linux 敏感），按目录 glob 解析。"""
    return next((FIXTURE_ROOT / name).glob("*.eprj3"))

NETBOARD = _index("NetBoard")
GOODBOARD = _index("GoodBoard")


def _report(index: Path):
    project = load_project(index)
    return build_report(project, run_rules(project))


class TestDiff(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="boardcheck-diff-"))
        self.project_dir = self.tmp / "NetBoard"
        shutil.copytree(NETBOARD.parent, self.project_dir)

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_before_after_fix(self) -> None:
        index = self.project_dir / "netboard.eprj3"
        before = _report(index)
        apply_fixes(plan_fixes(load_project(index)))
        after = _report(index)

        diff = diff_reports(before, after)
        self.assertEqual(diff["scoreDelta"], 9)
        self.assertEqual(len(diff["resolved"]), 3)
        self.assertEqual(diff["introduced"], [])
        self.assertEqual(diff["unchanged"], [])

        rules = sorted(f["rule"] for f in diff["resolved"])
        self.assertEqual(rules, ["SCH-007", "SCH-008", "SCH-009"])

    def test_no_change(self) -> None:
        report = _report(GOODBOARD)
        diff = diff_reports(report, report)
        self.assertEqual(diff["scoreDelta"], 0)
        self.assertEqual(diff["resolved"], [])
        self.assertEqual(diff["introduced"], [])

    def test_markdown(self) -> None:
        diff = diff_reports(_report(NETBOARD), _report(GOODBOARD))
        md = to_diff_markdown(diff)
        self.assertIn("改版对比", md)
        self.assertIn("评分", md)


if __name__ == "__main__":
    unittest.main()