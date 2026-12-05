"""BoardCheck MCP server（stdio）。

不依赖任何第三方 SDK：直接实现 MCP 的换行分隔 JSON-RPC 2.0 传输，
让 Claude Code / DSH / Qoder 等任意 MCP 客户端都能直接调用 BoardCheck。

暴露的工具：
- inspect_project  审查一个 .eprj3 工程，返回结构化报告
- project_stats    只读工程结构统计（不跑规则）
- list_rules       列出全部规则（含维度与修复建议说明）
"""

from __future__ import annotations

import json
import sys
from typing import Any, Callable

from . import __version__
from .eprj3 import load_project
from .report import build_report, to_brief
from .rules import RULES, run_rules

PROTOCOL_VERSION = "2024-11-05"

__all__ = ["MCP_SERVER", "handle_message", "serve", "TOOLS"]


def _tool_inspect(arguments: dict[str, Any]) -> dict[str, Any]:
    path = arguments.get("path")
    if not isinstance(path, str) or not path.strip():
        raise ValueError("缺少参数 path（.eprj3 文件或工程目录）")
    project = load_project(path)
    only = arguments.get("rules")
    findings = run_rules(project, only=set(only) if isinstance(only, list) and only else None)
    report = build_report(project, findings)
    severity = arguments.get("severity")
    if isinstance(severity, str) and severity in {"error", "warn", "info"}:
        rank = {"error": 0, "warn": 1, "info": 2}
        report["findings"] = [f for f in report["findings"] if rank[f["severity"]] <= rank[severity]]
        report["summary"]["total"] = len(report["findings"])
    return report


def _tool_stats(arguments: dict[str, Any]) -> dict[str, Any]:
    path = arguments.get("path")
    if not isinstance(path, str) or not path.strip():
        raise ValueError("缺少参数 path（.eprj3 文件或工程目录）")
    return load_project(path).stats()


def _tool_rules(_arguments: dict[str, Any]) -> list[dict[str, Any]]:
    return [
        {"id": r.id, "title": r.title, "dimension": r.dimension, "description": r.description}
        for r in RULES
    ]


def _tool_brief(arguments: dict[str, Any]) -> str:
    path = arguments.get("path")
    if not isinstance(path, str) or not path.strip():
        raise ValueError("缺少参数 path（.eprj3 文件或工程目录）")
    project = load_project(path)
    return to_brief(build_report(project, run_rules(project)))


TOOLS: list[dict[str, Any]] = [
    {
        "name": "inspect_project",
        "description": "审查一个嘉立创EDA .eprj3 工程，返回评分、分级统计与逐条问题（含位置与修复建议）。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": ".eprj3 索引文件路径，或工程目录路径"},
                "severity": {"type": "string", "enum": ["error", "warn", "info"], "description": "只返回不低于该级别的问题"},
                "rules": {"type": "array", "items": {"type": "string"}, "description": "只运行指定规则 ID，如 [\"SCH-001\"]"},
            },
            "required": ["path"],
        },
    },
    {
        "name": "project_stats",
        "description": "读取工程结构统计（原理图/图页/器件/PCB 数量、文件数），不执行规则。",
        "inputSchema": {
            "type": "object",
            "properties": {"path": {"type": "string", "description": ".eprj3 索引文件路径或工程目录"}},
            "required": ["path"],
        },
    },
    {
        "name": "list_rules",
        "description": "列出 BoardCheck 当前支持的全部规则及其维度。",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "review_brief",
        "description": "输出一段可直接转述给用户的审查简报：结论、error/warn 分级与下一步建议（比完整报告短）。",
        "inputSchema": {
            "type": "object",
            "properties": {"path": {"type": "string", "description": ".eprj3 索引文件路径或工程目录"}},
            "required": ["path"],
        },
    },
]

_HANDLERS: dict[str, Callable[[dict[str, Any]], Any]] = {
    "inspect_project": _tool_inspect,
    "project_stats": _tool_stats,
    "list_rules": _tool_rules,
    "review_brief": _tool_brief,
}

MCP_SERVER = {"name": "boardcheck", "version": __version__}


def handle_message(msg: dict[str, Any]) -> dict[str, Any] | None:
    """处理一条 JSON-RPC 消息；通知类消息返回 None。"""
    method = msg.get("method")
    msg_id = msg.get("id")
    params = msg.get("params") or {}

    if msg_id is None:
        return None  # notification

    def ok(result: Any) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": msg_id, "result": result}

    def err(code: int, message: str) -> dict[str, Any]:
        return {"jsonrpc": "2.0", "id": msg_id, "error": {"code": code, "message": message}}

    if method == "initialize":
        return ok(
            {
                "protocolVersion": PROTOCOL_VERSION,
                "capabilities": {"tools": {"listChanged": False}},
                "serverInfo": MCP_SERVER,
            }
        )
    if method == "ping":
        return ok({})
    if method == "tools/list":
        return ok({"tools": TOOLS})
    if method == "tools/call":
        name = params.get("name")
        arguments = params.get("arguments") or {}
        handler = _HANDLERS.get(str(name))
        if handler is None:
            return err(-32602, f"未知工具: {name}")
        try:
            payload = handler(arguments)
        except Exception as exc:  # 工具错误要作为结果返回，而不是协议错误
            return ok({"content": [{"type": "text", "text": f"{type(exc).__name__}: {exc}"}], "isError": True})
        text = payload if isinstance(payload, str) else json.dumps(payload, ensure_ascii=False, indent=2)
        return ok({"content": [{"type": "text", "text": text}], "isError": False})
    return err(-32601, f"不支持的方法: {method}")


def serve(stdin=None, stdout=None) -> int:
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            stdout.write(json.dumps({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}) + "\n")
            stdout.flush()
            continue
        response = handle_message(msg)
        if response is not None:
            stdout.write(json.dumps(response, ensure_ascii=False) + "\n")
            stdout.flush()
    return 0