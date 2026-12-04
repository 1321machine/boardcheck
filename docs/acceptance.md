# 目标验收表（Target Acceptance Table）

> 赛事要求：提交时须提供“目标验收表”，评审据此逐项核验。本表随开发持续更新。

| # | 立项目标 | 验收标准（可核验） | 证据 | 状态 |
|---|---|---|---|---|
| 1 | 读取任意 `.eprj3` 工程 | 对给定工程输出器件/图页/PCB 统计，字段与工程实际一致 | `python -m boardcheck inspect <proj> --json` 输出 | ✅ 已完成（P0） |
| 2 | 规则引擎可独立运行 | 不联网、不接模型即可产出报告 | `python -m boardcheck inspect` | ✅ 已完成（P0） |
| 3 | 规则可被单测覆盖 | `python -m unittest discover -s tests` 全绿 | tests/ 输出 | ✅ 已完成（P0，11 条） |
| 4 | 至少 3 个可运行测试案例 | 正常板 / 问题板 / 边界板 / 网表板各一个夹具，预期结果写入 README | `tests/fixtures/` + README 表格 | ✅ 已完成（4/4） |
| 5 | 报告可直接给工程师看 | Markdown/HTML 报告含位置、证据、修复建议 | `reports/*.md`、`--html` | ✅ 已完成（P1） |
| 6 | 与 CLI 真实联动 | 通过 `lceda-pro invoke` 读取工程并复跑 DRC，与文件侧结论交叉验证 | `scripts/verify_with_cli.py`、`reports/verify-*.json` | ✅ 已完成（P3，器件数与悬空引脚均与 DRC 一致） |
| 7 | 可被 Agent 调用 | 提供 MCP server 与 SKILL.md，任一 Agent 平台可调用 | `mcp_server.py`、`SKILL.md`、`scripts/agent_demo.py`（真实 stdio 客户端端到端）、CI 已跑 | ✅ 已完成（P2/P4） |
| 8 | 模型可插拔 | ≥2 家模型厂商实测通过，记录模型名与版本 | `docs/models.md` | ⏳ 适配器已就绪（离线/mock 已测），真实厂商待 Key |
| 9 | 修复闭环 | 修复后 DRC 不退化，报告自动 diff | `docs/fix-demo.md` | ✅ 已完成（P3：91→100 分，DRC 2→0） |
| 10 | 可复现交付 | 新机器按 README 三条命令跑通 3 个案例 | [README「3 分钟演示」](../README.md) + `scripts/demo.py` | ✅ 已完成（一条命令跑通 4 个案例） |
| 11 | 演示视频 | 3 分钟内展示输入、操作、结果、异常处理 | `docs/video-storyboard.md` | ⏳ 分镜已完成，待录制 |
| 12 | 持续开发记录 | 仓库从立项起有连续 commit，非一次性上传 | GitHub commit 历史 | ⏳ 持续 |

## 变更记录

- 2026-12-04：建立本表；P0 完成项 1–3，案例 1 已落地。