"""把 BoardCheck 的文件侧结论与嘉立创EDA 编辑器侧事实做一次交叉验证。

流程：
1. `lceda-pro open --path <工程> --headless true` 建会话；
2. `lceda-pro invoke` 跑 scripts/js/drc_probe.js：取画布组件数 + 原理图 DRC 明细；
3. BoardCheck 本地解析同一个工程；
4. 对照两边：器件数是否一致、悬空引脚规则是否与 DRC 的 CHECKFLOATPIN 对得上；
5. `session close --destroy` 收尾，不留下窗口。

用法：
    python scripts/verify_with_cli.py <工程.eprj3> [--exe D:/lceda-pro/lceda-pro.exe] [--json out.json]
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from boardcheck import load_project  # noqa: E402
from boardcheck.report import build_report  # noqa: E402
from boardcheck.rules import run_rules  # noqa: E402

PROBE = REPO / "scripts" / "js" / "drc_probe.js"


def run_exe(exe: str, args: list[str], timeout: int = 240) -> dict:
    proc = subprocess.run([exe, *args], capture_output=True, timeout=timeout)
    out = proc.stdout.decode("utf-8", errors="replace").strip()
    if not out:
        raise RuntimeError(f"lceda-pro 无输出（exit={proc.returncode}）: {proc.stderr.decode('utf-8', errors='replace')[:400]}")
    return json.loads(out)


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("path", help=".eprj3 文件")
    ap.add_argument("--exe", default="D:/lceda-pro/lceda-pro.exe")
    ap.add_argument("--json", help="把交叉验证结果写到文件")
    args = ap.parse_args()

    project_path = Path(args.path).resolve()
    if not project_path.exists():
        print(f"工程不存在: {project_path}", file=sys.stderr)
        return 1

    # 文件侧
    project = load_project(project_path)
    findings = run_rules(project)
    report = build_report(project, findings)

    opened = run_exe(args.exe, ["open", "--path", project_path.as_posix(), "--headless", "true"])
    if not opened.get("ok"):
        print(json.dumps(opened, ensure_ascii=False), file=sys.stderr)
        return 1
    session = opened["value"]["sessionId"]

    try:
        probe = run_exe(
            args.exe,
            ["invoke", "--session", session, "--code-file", str(PROBE), "--timeout", "180000"],
        )
    finally:
        run_exe(args.exe, ["session", "close", "--session", session, "--destroy"])

    editor = probe.get("value") if probe.get("ok") else {"error": probe.get("error")}
    editor_comps = sum(b.get("components", 0) for b in editor.get("boards", []) if isinstance(b, dict))
    drc_errors = editor.get("drcErrors", [])
    drc_float = [e for e in drc_errors if str(e.get("rule", "")).upper() == "CHECKFLOATPIN"]
    file_float = [f for f in report["findings"] if f["rule"] == "SCH-007"]

    cross = {
        "fileComponentCount": report["project"]["schematicComponents"],
        "editorComponentCount": editor_comps,
        "componentsMatch": report["project"]["schematicComponents"] == editor_comps,
        "fileFloatingPins": len(file_float),
        "drcFloatingPins": len(drc_float),
        "drcErrorCount": len(drc_errors),
        "drcErrors": drc_errors[:20],
        "boardcheckScore": report["score"],
        "ok": (
            report["project"]["schematicComponents"] == editor_comps
            and len(file_float) == len(drc_float)
        ),
    }

    result = {"project": str(project_path), "boardcheck": report["summary"], "editor": editor, "crossCheck": cross}
    text = json.dumps(result, ensure_ascii=False, indent=2)
    if args.json:
        Path(args.json).write_text(text, encoding="utf-8")
    print(text)
    return 0 if cross["ok"] else 2


if __name__ == "__main__":
    raise SystemExit(main())