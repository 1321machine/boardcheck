"""LLM 解释层测试：用本地 mock HTTP 服务验证协议，不依赖任何真实模型。"""

from __future__ import annotations

import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from boardcheck.llm import LlmConfig, build_messages, chat, config_from_env, explain, offline_summary
from boardcheck.eprj3 import load_project
from boardcheck.report import build_report
from boardcheck.rules import run_rules

BADBOARD = next((Path(__file__).parent / "fixtures" / "BadBoard").glob("*.eprj3"))


class _Handler(BaseHTTPRequestHandler):
    received: dict = {}

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(length).decode("utf-8"))
        _Handler.received = {
            "path": self.path,
            "auth": self.headers.get("Authorization"),
            "body": body,
        }
        payload = json.dumps(
            {"choices": [{"message": {"content": "整体判断：可打样。优先改位号重复。"}}]}
        ).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *args) -> None:  # 静音
        return


def _report():
    project = load_project(BADBOARD)
    return build_report(project, run_rules(project))


class TestLlm(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.server = HTTPServer(("127.0.0.1", 0), _Handler)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.server.shutdown()

    def test_config_from_env(self) -> None:
        import os

        os.environ["BOARDCHECK_LLM_BASE_URL"] = "http://x/v1"
        os.environ["BOARDCHECK_LLM_MODEL"] = "m"
        cfg = config_from_env()
        self.assertIsNotNone(cfg)
        self.assertEqual(cfg.endpoint, "http://x/v1/chat/completions")
        del os.environ["BOARDCHECK_LLM_BASE_URL"]
        del os.environ["BOARDCHECK_LLM_MODEL"]
        self.assertIsNone(config_from_env())

    def test_messages_contain_findings(self) -> None:
        msgs = build_messages(_report())
        self.assertEqual(msgs[0]["role"], "system")
        self.assertIn("SCH-002", msgs[1]["content"])

    def test_chat_against_mock(self) -> None:
        cfg = LlmConfig(base_url=f"http://127.0.0.1:{self.port}/v1", api_key="k-123", model="demo-model")
        text = chat(cfg, build_messages(_report()))
        self.assertIn("可打样", text)
        self.assertEqual(_Handler.received["path"], "/v1/chat/completions")
        self.assertEqual(_Handler.received["auth"], "Bearer k-123")
        self.assertEqual(_Handler.received["body"]["model"], "demo-model")

    def test_explain_llm_mode(self) -> None:
        cfg = LlmConfig(base_url=f"http://127.0.0.1:{self.port}/v1", api_key="k", model="demo-model")
        result = explain(_report(), cfg)
        self.assertEqual(result["mode"], "llm")
        self.assertEqual(result["model"], "demo-model")

    def test_explain_offline(self) -> None:
        result = explain(_report(), None)
        if result["mode"] == "offline":
            self.assertIn("优先处理", result["text"])
        else:  # 环境里恰好配了模型时，至少要能返回文本
            self.assertTrue(result["text"])

    def test_offline_summary_clean(self) -> None:
        report = {"project": {"name": "X"}, "score": 100, "findings": []}
        self.assertIn("未发现规则级问题", offline_summary(report))

    def test_unreachable_endpoint_falls_back(self) -> None:
        cfg = LlmConfig(base_url="http://127.0.0.1:9/v1", api_key="k", model="m", timeout=2)
        result = explain(_report(), cfg)
        self.assertEqual(result["mode"], "offline-fallback")
        self.assertIn("降级", result["text"])