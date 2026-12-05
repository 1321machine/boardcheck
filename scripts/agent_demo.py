"""端到端演示：以一个真实 MCP 客户端的方式驱动 BoardCheck。

    python scripts/agent_demo.py [工程路径]

做的事：
1. 启动 `python -m boardcheck mcp`（stdio）；
2. 握手 initialize → 发 notifications/initialized；
3. tools/list 看工具清单；
4. tools/call inspect_project 审查工程，打印评分与问题；
5. tools/call project_stats 取结构统计；
6. 关闭。

这也是给视频用的「Agent 调用过程」素材：全程是标准 JSON-RPC，没有任何私有协议。
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DEFAULT = REPO / "tests" / "fixtures" / "NetBoard"


class McpClient:
    def __init__(self) -> None:
        self.proc = subprocess.Popen(
            [sys.executable, "-m", "boardcheck", "mcp"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            cwd=str(REPO),
            text=True,
            encoding="utf-8",
            bufsize=1,
        )
        self.next_id = 0

    def _send(self, payload: dict) -> None:
        assert self.proc.stdin is not None
        self.proc.stdin.write(json.dumps(payload, ensure_ascii=False) + "\n")
        self.proc.stdin.flush()

    def _read(self) -> dict:
        assert self.proc.stdout is not None
        line = self.proc.stdout.readline()
        if not line:
            raise RuntimeError("MCP server 意外关闭")
        return json.loads(line)

    def request(self, method: str, params: dict | None = None) -> dict:
        self.next_id += 1
        self._send({"jsonrpc": "2.0", "id": self.next_id, "method": method, "params": params or {}})
        return self._read()

    def notify(self, method: str) -> None:
        self._send({"jsonrpc": "2.0", "method": method})

    def call_tool(self, name: str, arguments: dict) -> dict:
        resp = self.request("tools/call", {"name": name, "arguments": arguments})
        return resp["result"]

    def close(self) -> None:
        if self.proc.stdin:
            self.proc.stdin.close()
        try:
            self.proc.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.proc.kill()


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

    target = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else DEFAULT
    print(f"目标工程: {target}\n")

    client = McpClient()
    try:
        init = client.request("initialize", {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "boardcheck-demo", "version": "0.1"}})
        info = init["result"]
        print(f"① 握手: server={info['serverInfo']['name']} v{info['serverInfo']['version']} protocol={info['protocolVersion']}")
        client.notify("notifications/initialized")

        tools = client.request("tools/list")["result"]["tools"]
        print(f"② 工具清单: {', '.join(t['name'] for t in tools)}")

        result = client.call_tool("inspect_project", {"path": str(target)})
        if result.get("isError"):
            print(f"③ inspect_project 失败: {result['content'][0]['text']}")
            return 1
        report = json.loads(result["content"][0]["text"])
        print(f"③ inspect_project: score={report['score']} findings={len(report['findings'])}")
        for f in report["findings"]:
            print(f"   [{f['severity']}] {f['rule']} @ {f['location']}: {f['message']}")

        stats = json.loads(client.call_tool("project_stats", {"path": str(target)})["content"][0]["text"])
        print(f"④ project_stats: 图页 {stats['pages']} / 原理图器件 {stats['schematicComponents']} / PCB {len(stats['pcbs'])}")

        brief = client.call_tool("review_brief", {"path": str(target)})["content"][0]["text"]
        print(f"⑤ review_brief: {brief.splitlines()[0]}")

        rules = json.loads(client.call_tool("list_rules", {})["content"][0]["text"])
        print(f"⑥ list_rules: {len(rules)} 条（{', '.join(r['id'] for r in rules)}）")
    finally:
        client.close()

    print("\nMCP 端到端演示通过 ✔")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())