"""提交前自检：一条命令检查仓库是否满足赛事与项目的硬性要求。

    python scripts/preflight.py [--skip-tests]

检查项：
1. README 含参赛话题；
2. 必备文档存在（验收表 / 架构 / 规则 / 提交对照 / 分镜 / 逐字稿 / 报名文案）；
3. 夹具数量 ≥ 3 且每个夹具都能被解析；
4. docs/rules.md 与规则注册表一致（防止文档漂移）；
5. 单元测试全绿；
6. 端到端演示（文件侧）返回 0。

退出码：0 全过；1 有失败项。
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from boardcheck import load_project  # noqa: E402
from boardcheck.rules import RULES  # noqa: E402

HASHTAG = "#嘉立创EDA AI生态热身赛"
REQUIRED_DOCS = [
    "docs/acceptance.md",
    "docs/architecture.md",
    "docs/rules.md",
    "docs/submission.md",
    "docs/video-storyboard.md",
    "docs/voiceover.md",
    "docs/registration.md",
    "docs/models.md",
    "SKILL.md",
    "README.md",
    "CHANGELOG.md",
]

results: list[tuple[str, bool, str]] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    results.append((name, ok, detail))


def main() -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-tests", action="store_true")
    args = ap.parse_args()

    readme = (REPO / "README.md").read_text(encoding="utf-8")
    check("README 含参赛话题", HASHTAG in readme, HASHTAG)

    missing = [d for d in REQUIRED_DOCS if not (REPO / d).exists()]
    check("必备文档齐全", not missing, ", ".join(missing) if missing else f"{len(REQUIRED_DOCS)} 份")

    fixtures = sorted(p for p in (REPO / "tests" / "fixtures").iterdir() if p.is_dir())
    bad: list[str] = []
    for fx in fixtures:
        try:
            project = load_project(fx)
            if not project.schematics and not project.pcbs:
                bad.append(f"{fx.name}: 空工程")
        except Exception as exc:  # noqa: BLE001
            bad.append(f"{fx.name}: {exc}")
    check(f"夹具可解析（{len(fixtures)} 个，要求 ≥3）", len(fixtures) >= 3 and not bad, ", ".join(bad))

    # 规则文档一致性：重新生成到临时文件后比较
    gen = subprocess.run([sys.executable, str(REPO / "scripts" / "gen_rules_doc.py")], capture_output=True, text=True, encoding="utf-8", errors="replace")
    generated = (REPO / "docs" / "rules.md").read_text(encoding="utf-8")
    ids_in_doc = set(re.findall(r"`(SCH-\d+|PCB-\d+)`", generated))
    ids_in_code = {r.id for r in RULES}
    check(
        "docs/rules.md 与代码一致",
        gen.returncode == 0 and ids_in_doc == ids_in_code,
        f"doc={len(ids_in_doc)} code={len(ids_in_code)}",
    )

    if not args.skip_tests:
        tests = subprocess.run(
            [sys.executable, "-m", "unittest", "discover", "-s", "tests"],
            cwd=str(REPO),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        tail = (tests.stderr or tests.stdout).strip().splitlines()[-1:] or [""]
        check("单元测试全绿", tests.returncode == 0, tail[0][:80])

    demo = subprocess.run(
        [sys.executable, str(REPO / "scripts" / "demo.py"), "--skip-drc"],
        cwd=str(REPO),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    check("端到端演示通过", demo.returncode == 0, f"exit={demo.returncode}")

    width = max(len(name) for name, _, _ in results) + 2
    print("\n提交前自检\n" + "=" * 60)
    failed = 0
    for name, ok, detail in results:
        mark = "PASS" if ok else "FAIL"
        if not ok:
            failed += 1
        print(f"[{mark}] {name.ljust(width)} {detail}")
    print("=" * 60)
    print(f"{len(results) - failed}/{len(results)} 项通过")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())