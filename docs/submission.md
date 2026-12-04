# 提交材料对照表

> 赛事要求逐条对照，评审可按本表核验。提交前把「状态」列全部打勾。

## 0. 参赛信息

| 项 | 内容 |
|---|---|
| 项目名 | BoardCheck（板检） |
| 赛道 | AI Agent 赛道（Agent Skill + MCP + CLI） |
| 参赛话题 | `#嘉立创EDA AI生态热身赛` |
| 仓库 | https://github.com/1321machine/boardcheck |
| 演示视频 | （待填链接） |
| 报名立项 | （待填，报名页截图/编号） |

## 1. 硬性要求

| 要求 | 我们的做法 | 证据 | 状态 |
|---|---|---|---|
| 原创、赛事期间新立项 | 2026-12-04 起从零开发，全部 commit 可查 | `git log` | ✅ |
| 实质接入 CLI / `.eprj3` | 直接解析 `.eprj3` 文本；`scripts/verify_with_cli.py` 调 `lceda-pro` 跑 DRC 交叉验证 | `docs/fix-demo.md` | ✅ |
| 实际可用、可复现 | 一条命令跑通审查→修复→复验 | `scripts/demo.py` | ✅ |
| GitHub 公开仓库 | 12 次提交已推送 | https://github.com/1321machine/boardcheck | ✅ |
| 中文 README | `README.md` | — | ✅ |
| 目标验收表 | `docs/acceptance.md`（12 项） | — | ✅ |
| ≥3 个可运行测试案例 | 4 个夹具 + 50 条单测 + CI | `tests/`、`.github/workflows/ci.yml` | ✅ |
| 演示视频 | 分镜 + 逐字稿就绪，待录制 | `docs/video-storyboard.md`、`docs/voiceover.md` | ⏳ |
| 保留参赛话题 | README 顶部与视频简介 | `README.md` | ✅ |
| 连续开发记录 | 11 次 commit，按功能分阶段 | `git log` | ✅ |

## 2. 评分维度自评

| 维度 | 我们有什么 |
|---|---|
| 实际功能 | 12 条规则跨电气/可制造/文档/采购；评分、分级、定位、修复建议；HTML/Markdown/JSON 三态输出 |
| 技术实现 | 自研 `.eprj3` 解析（记录层→文档→器件→引脚→网络）；并查集网表重建；引脚坐标含旋转/镜像换算；与 DRC 规则名对齐；零第三方依赖 |
| 应用表现 | 91→100 分、DRC 2→0 的闭环；4 个真实夹具；`boardcheck diff` 支持改版复验 |
| 工程能力 | 50 条单测、GitHub Actions、`.bak` 备份、幂等修复、错误降级（模型不可用仍可用） |
| 社区贡献 | 可批量审查开源工程（规划中）；规则可扩展，文档公开 |

## 3. 提交前检查清单

- [x] GitHub 仓库公开可访问
- [ ] README 顶部话题完整保留
- [ ] 4 个夹具随仓库一起提交（可离线复现）
- [ ] `python -m unittest discover -s tests` 全绿
- [ ] `python scripts/demo.py --skip-drc` 返回 0
- [ ] 视频可公开访问，简介带话题
- [ ] 验收表状态与实际一致（不夸大）
- [ ] 报名立项信息已提交并截图留存