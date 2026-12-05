"""BoardCheck MCP server 测试：不依赖任何外部 MCP SDK。"""

from __future__ import annotations

import io
import json
import unittest
from pathlib import Path

from boardcheck.mcp_server import PROTOCOL_VERSION, TOOLS, handle_message, serve

FIXTURE_ROOT = Path(__file__).parent / "fixtures"


def _index(name: str) -> Path:
    """夹具索引文件名大小写由编辑器决定（Windows 不敏感、Linux 敏感），按目录 glob 解析。"""
    return next((FIXTURE_ROOT / name).glob("*.eprj3"))

GOODBOARD = _index("GoodBoard")
BADBOARD = _index("BadBoard")


class TestMcpProtocol(unittest.TestCase):
    def test_initialize(self) -> None:
        resp = handle_message({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
        assert resp is not None
        self.assertEqual(resp["result"]["protocolVersion"], PROTOCOL_VERSION)
        self.assertEqual(resp["result"]["serverInfo"]["name"], "boardcheck")
        self.assertIn("tools", resp["result"]["capabilities"])

    def test_tools_list(self) -> None:
        resp = handle_message({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})
        assert resp is not None
        names = [t["name"] for t in resp["result"]["tools"]]
        self.assertEqual(names, ["inspect_project", "project_stats", "list_rules", "review_brief"])
        for tool in TOOLS:
            self.assertIn("inputSchema", tool)

    def test_notification_has_no_response(self) -> None:
        self.assertIsNone(handle_message({"jsonrpc": "2.0", "method": "notifications/initialized"}))

    def test_unknown_method(self) -> None:
        resp = handle_message({"jsonrpc": "2.0", "id": 3, "method": "no/such"})
        assert resp is not None
        self.assertEqual(resp["error"]["code"], -32601)


class TestMcpTools(unittest.TestCase):
    def _call(self, name: str, arguments: dict) -> dict:
        resp = handle_message(
            {"jsonrpc": "2.0", "id": 9, "method": "tools/call", "params": {"name": name, "arguments": arguments}}
        )
        assert resp is not None
        return resp["result"]

    def test_inspect_good_board(self) -> None:
        result = self._call("inspect_project", {"path": str(GOODBOARD)})
        self.assertFalse(result["isError"])
        report = json.loads(result["content"][0]["text"])
        self.assertEqual(report["score"], 100)
        self.assertEqual(report["findings"], [])

    def test_inspect_bad_board_filtered(self) -> None:
        result = self._call("inspect_project", {"path": str(BADBOARD), "severity": "error"})
        report = json.loads(result["content"][0]["text"])
        self.assertTrue(report["findings"])
        self.assertTrue(all(f["severity"] == "error" for f in report["findings"]))

    def test_missing_path(self) -> None:
        result = self._call("inspect_project", {})
        self.assertTrue(result["isError"])

    def test_list_rules(self) -> None:
        result = self._call("list_rules", {})
        rules = json.loads(result["content"][0]["text"])
        self.assertGreaterEqual(len(rules), 10)
        self.assertIn("SCH-001", [r["id"] for r in rules])

    def test_review_brief_returns_text(self) -> None:
        result = self._call("review_brief", {"path": str(BADBOARD)})
        self.assertFalse(result["isError"])
        text = result["content"][0]["text"]
        self.assertIn("工程 BadBoard", text)
        self.assertIn("必须先改", text)


class TestServeLoop(unittest.TestCase):
    def test_stdio_roundtrip(self) -> None:
        stdin = io.StringIO(
            json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}})
            + "\n"
            + json.dumps({"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "list_rules", "arguments": {}}})
            + "\n"
        )
        stdout = io.StringIO()
        self.assertEqual(serve(stdin, stdout), 0)
        lines = [json.loads(line) for line in stdout.getvalue().splitlines()]
        self.assertEqual(len(lines), 2)
        self.assertEqual(lines[0]["id"], 1)
        self.assertEqual(lines[1]["id"], 2)