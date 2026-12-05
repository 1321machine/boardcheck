"""生成在线样例：把几个夹具的 HTML 报告输出到 docs/samples/，并生成 docs/index.html。

配合 GitHub Pages（source = /docs），评审点开链接就能看到真实报告，无需安装环境。

    python scripts/gen_samples.py
"""

from __future__ import annotations

import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))

from boardcheck import load_project  # noqa: E402
from boardcheck.report import build_report, to_html  # noqa: E402
from boardcheck.rules import run_rules  # noqa: E402

FIXTURES = [
    ("PowerBoard", "电源板：VDD 缺去耦电容", "一个真实会遇到的电源问题"),
    ("BadBoard", "问题板：重复位号 / 空图页 / 无板框", "文档与制造性问题"),
    ("NetBoard", "网表板：悬空引脚 / 单端网络 / 悬空导线", "电气连通性问题"),
    ("GoodBoard", "正常板：0 问题、100 分", "对照组"),
    ("TraceBoard", "走线板：电源细线 + 超细信号线", "PCB 侧规则"),
]


def main() -> int:
    samples = REPO / "docs" / "samples"
    samples.mkdir(parents=True, exist_ok=True)

    cards: list[str] = []
    for name, title, subtitle in FIXTURES:
        folder = REPO / "tests" / "fixtures" / name
        index = next(folder.glob("*.eprj3"))
        project = load_project(index)
        report = build_report(project, run_rules(project))
        out = samples / f"{name}.html"
        out.write_text(to_html(report), encoding="utf-8")
        color = "#1e8e3e" if report["score"] >= 90 else ("#b06000" if report["score"] >= 70 else "#d93025")
        cards.append(
            f'<a class="card" href="samples/{name}.html">'
            f'<div class="score" style="color:{color}">{report["score"]}</div>'
            f'<div class="name">{name}</div>'
            f'<div class="desc">{title}</div>'
            f'<div class="sub">{subtitle} · 问题 {len(report["findings"])} 条</div>'
            "</a>"
        )
        print(f"{name}: score={report['score']} findings={len(report['findings'])}")

    html = f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<title>BoardCheck 样例报告</title>
<style>
  body {{ font-family: -apple-system, "Segoe UI", "Microsoft YaHei", sans-serif; margin: 48px auto; max-width: 900px; color: #222; }}
  h1 {{ font-size: 26px; margin-bottom: 4px; }}
  .meta {{ color: #666; margin-bottom: 28px; }}
  .grid {{ display: grid; grid-template-columns: repeat(auto-fill, minmax(240px, 1fr)); gap: 16px; }}
  .card {{ border: 1px solid #e5e5e5; border-radius: 10px; padding: 18px; text-decoration: none; color: inherit; }}
  .card:hover {{ border-color: #1a73e8; box-shadow: 0 2px 10px rgba(0,0,0,.06); }}
  .score {{ font-size: 34px; font-weight: 700; }}
  .name {{ font-weight: 600; margin-top: 6px; }}
  .desc {{ color: #333; font-size: 14px; margin-top: 6px; }}
  .sub {{ color: #888; font-size: 12px; margin-top: 6px; }}
  footer {{ margin-top: 32px; color: #888; font-size: 13px; }}
</style>
</head>
<body>
<h1>BoardCheck 样例报告</h1>
<div class="meta">嘉立创EDA <code>.eprj3</code> 工程审查 · 点开任意一张卡片查看完整报告</div>
<div class="grid">
{chr(10).join(cards)}
</div>
<footer>
  仓库：<a href="https://github.com/1321machine/boardcheck">github.com/1321machine/boardcheck</a> ·
  这些报告由 <code>scripts/gen_samples.py</code> 从仓库自带夹具自动生成
</footer>
</body>
</html>
"""
    (REPO / "docs" / "index.html").write_text(html, encoding="utf-8")
    print("wrote docs/index.html")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())