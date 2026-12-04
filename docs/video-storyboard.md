# 演示视频分镜脚本（目标 3 分钟）

> 赛事要求：说明目标用户与场景、展示真实输入与可核验结果、演示异常处理、对照立项目标说明完成情况。
> 录制建议：1080p、窗口最大化、字号调大（终端 16pt），一次性录完再剪，不追求专业剪辑。

## 物料清单

- 一份「有问题」的工程：仓库自带 `tests/fixtures/NetBoard`（可直接投屏）
- 一台能跑 `lceda-pro` 的机器（用于第 5 段的 DRC 对照）
- 终端 + 浏览器（GitHub 仓库页、报告 HTML）

## 分镜

| 时间 | 画面 | 台词 / 字幕 |
|---|---|---|
| 0:00–0:20 | 桌面 / 工程目录树 | 「画完板子，DRC 过了就代表没问题吗？去耦、测试点、位号、BOM 这些，DRC 其实不管。」 |
| 0:20–0:40 | README 首屏 | 「BoardCheck 是一个面向嘉立创EDA `.eprj3` 工程的 AI 设计审查 Agent：读文件、建网表、跑规则、出报告，还能把机械问题改回去。」 |
| 0:40–1:10 | 终端执行 `python -m boardcheck inspect ...` | 「一条命令，3 秒出结果：91 分，3 条问题——悬空引脚、单引脚网络、悬空导线，每条都带坐标和修复建议。」 |
| 1:10–1:30 | 打开 `reports/*.html` | 「报告可以直接发给同事：分维度统计、逐条定位、修复建议。HTML 单文件，不依赖任何服务。」 |
| 1:30–1:50 | 终端 `lceda-pro invoke` 的 DRC 对照 | 「我们不是自说自话：同一个工程丢进编辑器跑 DRC，`CHECKFLOATPIN` 和 `SHOWDANDLING` 与我们两条规则逐条对上。」 |
| 1:50–2:20 | 终端 `boardcheck fix --apply` | 「机械问题一键修：删除悬空导线、给悬空引脚补 No-Connect，改前自动备份，改完 `format validate` 通过。」 |
| 2:20–2:40 | 复审 + DRC 复验 | 「复审 100 分、0 问题；编辑器 DRC 从 2 条警告降到 0。改完还能 diff，能回滚。」 |
| 2:40–3:00 | MCP 配置 + 模型接入 | 「它还是个 MCP server：Claude Code、DSH、Qoder 都能直接调用；接上任意 OpenAI 兼容模型，报告就变成一段评审结论。模型不可用时会自动降级，工具永远可用。」 |

## 异常处理演示（必录，20 秒）

任选其一：

- 传一个不存在的路径 → 报错清晰、不崩溃；
- 把模型端点写成不可达地址 → `mode=offline-fallback`，仍然输出摘要；
- 对一个本来 100 分的工程跑 `fix` → 输出「没有可自动修复的问题」，不改文件。

## 结尾（10 秒）

「BoardCheck：让 AI 真正读懂工程，让工具真正解决问题。」+ 仓库地址 + 参赛话题 `#嘉立创EDA AI生态热身赛`

## 录制命令速查

```bash
# 1. 审查
python -m boardcheck inspect tests/fixtures/NetBoard/netboard.eprj3 --html reports/demo.html

# 2. 与编辑器 DRC 对照
python scripts/verify_with_cli.py tests/fixtures/NetBoard/netboard.eprj3

# 3. 一键修复 + 复审（在临时副本上，脚本会自己拷贝）
python scripts/demo.py --skip-drc

# 4. MCP 自检
echo '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}' | python -m boardcheck mcp

# 5. 模型解释（可选）
python -m boardcheck explain tests/fixtures/NetBoard/netboard.eprj3
```

## 剪辑注意

- 关键输出（分数、DRC 条数）在画面上停留 ≥ 3 秒；
- 终端背景用深色，字体 ≥ 16pt，避免小字看不清；
- 不要加速到看不出操作步骤，评审要看的是「真实输入 → 可核验结果」。