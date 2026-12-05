"""BoardCheck 命令行入口。

用法：
    python -m boardcheck inspect <工程.eprj3> [--json out.json] [--md out.md]
    python -m boardcheck rules
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .eprj3 import load_project
from .report import build_report, to_html, to_markdown
from .rules import RULES, run_rules


def _cmd_inspect(args: argparse.Namespace) -> int:
    project = load_project(args.path)
    findings = run_rules(project, only=set(args.only) if args.only else None)
    report = build_report(project, findings)

    text = json.dumps(report, ensure_ascii=False, indent=2)
    if args.json:
        Path(args.json).write_text(text, encoding="utf-8")
    else:
        print(text)

    if args.md:
        Path(args.md).write_text(to_markdown(report), encoding="utf-8")
    if args.html:
        Path(args.html).write_text(to_html(report), encoding="utf-8")

    sev = report["summary"]["bySeverity"]
    print(
        f"[boardcheck] {project.name}: score={report['score']} "
        f"error={sev.get('error', 0)} warn={sev.get('warn', 0)} info={sev.get('info', 0)}",
        file=sys.stderr,
    )

    if args.fail_on == "none":
        return 0
    if args.fail_on == "error" and sev.get("error", 0) > 0:
        return 2
    if args.fail_on == "warn" and (sev.get("error", 0) + sev.get("warn", 0)) > 0:
        return 2
    return 0


def _cmd_rules(_args: argparse.Namespace) -> int:
    rows = [{"id": r.id, "title": r.title, "dimension": r.dimension, "description": r.description} for r in RULES]
    print(json.dumps(rows, ensure_ascii=False, indent=2))
    return 0


def _cmd_explain(args: argparse.Namespace) -> int:
    from .llm import LlmConfig, explain

    project = load_project(args.path)
    report = build_report(project, run_rules(project))
    config = None
    if args.base_url and args.model:
        config = LlmConfig(base_url=args.base_url, api_key=args.api_key or "", model=args.model)
    result = explain(report, config)

    text = result["text"]
    print(text)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    print(f"\n[boardcheck] mode={result['mode']} model={result['model']}", file=sys.stderr)
    return 0


def _cmd_fix(args: argparse.Namespace) -> int:
    from .fixers import apply_fixes, plan_fixes

    project = load_project(args.path)
    before = build_report(project, run_rules(project))
    kinds = set(args.kind) if args.kind else None
    changes = plan_fixes(project, kinds)

    if not changes:
        print("没有可自动修复的问题。")
        return 0

    print("修复计划：")
    for change in changes:
        print(f"  - [{change.kind}] {change.summary}")

    if not args.apply:
        print(json.dumps({"dryRun": True, "changes": [c.to_dict() for c in changes]}, ensure_ascii=False, indent=2))
        return 0

    result = apply_fixes(changes, backup=not args.no_backup)
    after_project = load_project(args.path)
    after = build_report(after_project, run_rules(after_project))
    result["scoreBefore"] = before["score"]
    result["scoreAfter"] = after["score"]
    result["findingsBefore"] = len(before["findings"])
    result["findingsAfter"] = len(after["findings"])
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print(
        f"[boardcheck] score {before['score']} -> {after['score']}, "
        f"findings {len(before['findings'])} -> {len(after['findings'])}"
    )
    return 0


def _cmd_diff(args: argparse.Namespace) -> int:
    from .report import diff_reports, to_diff_markdown

    before = build_report(load_project(args.before), run_rules(load_project(args.before)))
    after = build_report(load_project(args.after), run_rules(load_project(args.after)))
    diff = diff_reports(before, after)
    print(to_diff_markdown(diff))
    if args.md:
        Path(args.md).write_text(to_diff_markdown(diff), encoding="utf-8")
    if args.json:
        Path(args.json).write_text(json.dumps(diff, ensure_ascii=False, indent=2), encoding="utf-8")
    print(
        f"[boardcheck] score {diff['before']['score']} -> {diff['after']['score']} "
        f"(resolved {len(diff['resolved'])}, introduced {len(diff['introduced'])})"
    )
    return 0


def _cmd_brief(args: argparse.Namespace) -> int:
    from .report import to_brief

    project = load_project(args.path)
    text = to_brief(build_report(project, run_rules(project)))
    print(text)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    return 0


def _cmd_mcp(_args: argparse.Namespace) -> int:
    from .mcp_server import serve

    return serve()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="boardcheck", description="嘉立创EDA .eprj3 工程审查工具")
    parser.add_argument("--version", action="version", version=f"boardcheck {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_inspect = sub.add_parser("inspect", help="审查一个 .eprj3 工程")
    p_inspect.add_argument("path", help=".eprj3 索引文件或其所在目录")
    p_inspect.add_argument("--json", help="把 JSON 报告写到该文件（默认打印到 stdout）")
    p_inspect.add_argument("--md", help="额外写一份 Markdown 报告")
    p_inspect.add_argument("--html", help="额外写一份 HTML 报告（可直接分享/归档）")
    p_inspect.add_argument("--only", nargs="*", help="只运行指定规则，如 --only SCH-001 PCB-001")
    p_inspect.add_argument(
        "--fail-on",
        choices=["error", "warn", "none"],
        default="none",
        help="达到该级别时以退出码 2 结束（便于 CI）",
    )
    p_inspect.set_defaults(func=_cmd_inspect)

    p_rules = sub.add_parser("rules", help="列出全部规则")
    p_rules.set_defaults(func=_cmd_rules)

    p_mcp = sub.add_parser("mcp", help="以 MCP server 方式运行（stdio，供 Agent 调用）")
    p_mcp.set_defaults(func=_cmd_mcp)

    p_explain = sub.add_parser("explain", help="用模型把报告讲成评审结论（无模型时自动降级）")
    p_explain.add_argument("path", help=".eprj3 索引文件或其所在目录")
    p_explain.add_argument("--model", help="模型名，如 deepseek-chat")
    p_explain.add_argument("--base-url", help="OpenAI 兼容端点，如 https://api.deepseek.com/v1")
    p_explain.add_argument("--api-key", help="API Key（更推荐用环境变量 BOARDCHECK_LLM_API_KEY）")
    p_explain.add_argument("--out", help="把评审结论写到文件")
    p_explain.set_defaults(func=_cmd_explain)

    p_fix = sub.add_parser("fix", help="自动修复机械性问题（默认 dry-run）")
    p_fix.add_argument("path", help=".eprj3 索引文件或其所在目录")
    p_fix.add_argument(
        "--kind",
        nargs="*",
        help="修复类型：remove-dangling-wire / mark-no-connect（默认全部）",
    )
    p_fix.add_argument("--apply", action="store_true", help="真正写入（默认只打印计划）")
    p_fix.add_argument("--no-backup", action="store_true", help="不生成 .bak 备份（不推荐）")
    p_fix.set_defaults(func=_cmd_fix)

    p_diff = sub.add_parser("diff", help="对比两份工程/两个版本的审查结果（改版复验）")
    p_diff.add_argument("before", help="旧版本 .eprj3")
    p_diff.add_argument("after", help="新版本 .eprj3")
    p_diff.add_argument("--md", help="把对比报告写成 Markdown")
    p_diff.add_argument("--json", help="把对比结果写成 JSON")
    p_diff.set_defaults(func=_cmd_diff)

    p_brief = sub.add_parser("brief", help="输出给 AI/人快速阅读的审查简报（比完整报告短）")
    p_brief.add_argument("path", help=".eprj3 索引文件或其所在目录")
    p_brief.add_argument("--out", help="把简报写到文件")
    p_brief.set_defaults(func=_cmd_brief)
    return parser


def main(argv: list[str] | None = None) -> int:
    # Windows 控制台默认 GBK，中文报告会乱码；统一切到 UTF-8。
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())