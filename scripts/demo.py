"""3 分钟演示脚本：复制夹具 → 审查 → 修复 → 复审 → 编辑器 DRC 复验。

    python scripts/demo.py            # 完整演示（含 lceda-pro DRC）
    python scripts/demo.py --skip-drc # 只跑文件侧（无编辑器环境时）

所有改动都发生在 .demo/ 下的副本里，不会碰仓库里的夹具。
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from boardcheck import load_project  # noqa: E402
from boardcheck.fixers import apply_fixes, plan_fixes  # noqa: E402
from boardcheck.report import build_report  # noqa: E402
from boardcheck.rules import run_rules  # noqa: E402

FIXTURE = REPO / "tests" / "fixtures" / "NetBoard"
WORK = REPO / ".demo" / "NetBoard"


def hr(title: str) -> None:
    print("\n" + "=" * 60)
    print(title)
    print("=" * 60)


def inspect(index: Path) -> dict:
    project = load_project(index)
    return build_report(project, run_rules(project))


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--exe", default="D:/lceda-pro/lceda-pro.exe")
    ap.add_argument("--skip-drc", action="store_true")
    args = ap.parse_args()

    if WORK.parent.exists():
        shutil.rmtree(WORK.parent)
    WORK.parent.mkdir(parents=True)
    shutil.copytree(FIXTURE, WORK)
    index = next(WORK.glob("*.eprj3"))

    hr("① 准备：复制一个「有问题」的工程（悬空导线 / 悬空引脚 / 单引脚网络）")
    print(f"工作副本: {WORK}")

    hr("② 体检：boardcheck inspect")
    before = inspect(index)
    print(f"score = {before['score']}  findings = {len(before['findings'])}")
    for f in before["findings"]:
        print(f"  [{f['severity']}] {f['rule']} @ {f['location']}: {f['message']}")

    if not args.skip_drc:
        hr("③ 对照：编辑器 DRC（真实运行 lceda-pro）")
        out = subprocess.run(
            [sys.executable, str(REPO / "scripts" / "verify_with_cli.py"), str(index)],
            capture_output=True,
        )
        if out.returncode in (0, 2):
            data = json.loads(out.stdout.decode("utf-8", errors="replace"))
            cross = data["crossCheck"]
            print(f"DRC 警告 {cross['drcErrorCount']} 条：")
            for e in cross["drcErrors"]:
                print(f"  - {e['rule']}")
            print(f"文件侧悬空引脚 {cross['fileFloatingPins']} / DRC {cross['drcFloatingPins']}，器件数 {cross['fileComponentCount']} vs {cross['editorComponentCount']}")
        else:
            print("（DRC 对照跳过：lceda-pro 不可用）")

    hr("④ 修复：boardcheck fix --apply")
    changes = plan_fixes(load_project(index))
    for c in changes:
        print(f"  - {c.summary}")
    result = apply_fixes(changes)
    print(f"改动文件 {len(result['files'])} 个，删除 {result['removedLines']} 行，新增 {result['addedLines']} 行（已备份 .bak）")

    hr("⑤ 复审：boardcheck inspect")
    after = inspect(index)
    print(f"score = {after['score']}  findings = {len(after['findings'])}")

    if not args.skip_drc:
        hr("⑥ 复验：修复后编辑器 DRC")
        out = subprocess.run(
            [sys.executable, str(REPO / "scripts" / "verify_with_cli.py"), str(index)],
            capture_output=True,
        )
        if out.returncode in (0, 2):
            data = json.loads(out.stdout.decode("utf-8", errors="replace"))
            cross = data["crossCheck"]
            print(f"DRC 警告 {cross['drcErrorCount']} 条；结果一致 = {cross['ok']}")
        else:
            print("（复验跳过：lceda-pro 不可用）")

    hr("结论")
    print(f"评分 {before['score']} → {after['score']}；问题 {len(before['findings'])} → {len(after['findings'])}")
    ok = after["score"] > before["score"] and not after["findings"]
    print("演示通过 ✔" if ok else "演示未达到预期 ✘")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())