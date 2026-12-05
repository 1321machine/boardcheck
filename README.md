# BoardCheck（板检）

> 面向嘉立创EDA专业版 `.eprj3` 工程的 **AI 设计审查与修复 Agent**：把“能出图”变成“能交付”。

`#嘉立创EDA AI生态热身赛`

仓库：**https://github.com/1321machine/boardcheck**

![CI](https://github.com/1321machine/boardcheck/actions/workflows/ci.yml/badge.svg)

**一句话**：读取嘉立创EDA 的 `.eprj3` 工程，重建「器件—引脚—导线—网络」模型，跑 16 条规则，
输出带位置与修复建议的评审报告，并把机械性问题直接改回去，改完用编辑器 DRC 复验。

**定位**：**设计完成后的交付前审查**——帮工程师和 AI Agent 在打样前把「DRC 不管、但会花钱」的问题找出来（电气连通、电源去耦、走线宽度、器件重叠、位号与 BOM 字段），并给出可执行的修改建议。

| 想做什么 | 命令 | 说明 |
|---|---|---|
| 体检 | `python -m boardcheck inspect x.eprj3 --html r.html` | 打分 + 逐条问题 + 修复建议 |
| 改版对比 | `python -m boardcheck diff old.eprj3 new.eprj3` | 已修复 / 新引入 / 分数变化 |
| 一键修复 | `python -m boardcheck fix x.eprj3 --apply` | 悬空导线、悬空引脚（自动备份） |
| 接入 Agent | `python -m boardcheck mcp` | MCP stdio，任意客户端可调 |
| 简报 | `python -m boardcheck brief x.eprj3` | 给 AI/人快速阅读的结论与下一步 |
| 讲人话 | `python -m boardcheck explain x.eprj3` | 任意 OpenAI 兼容模型，无模型自动降级 |

**证据**：7 个真实夹具 · 65 条单测 · 提交前自检 `python scripts/preflight.py` · 与编辑器 DRC 交叉验证（`CHECKFLOATPIN`/`SHOWDANDLING`）·
修复闭环 91→100 分、DRC 2→0 · 一条命令复现：`python scripts/demo.py`

**文档**：[验收表](docs/acceptance.md) · [规则清单](docs/rules.md) · [架构](docs/architecture.md) · [接入 Agent](docs/mcp.md) ·
[修复实测](docs/fix-demo.md) · [视频分镜](docs/video-storyboard.md) · [逐字稿](docs/voiceover.md) · [提交对照](docs/submission.md) · [报名文案](docs/registration.md)

---

## 它解决什么问题

DRC 只回答“几何与电气规则过不过”，回答不了工程师真正关心的四类问题：

| 维度 | DRC 管不到的典型问题 |
|---|---|
| 电气 | 单引脚网络、NC 未标注、同名网络、悬空使能脚 |
| 电源 | 去耦缺失、线宽与电流不匹配、地回流跨分割 |
| 可制造 | 丝印压焊盘、器件间距、板边距离、测试点覆盖率 |
| 可采购 / 文档 | 缺立创编号、位号重复、Value 缺失、BOM 与原理图不一致 |

BoardCheck 直接读取 `.eprj3`（纯文本、可 diff、可进 Git），建立“器件—网络—几何”模型，跑确定性的规则引擎，输出**带证据、带位置、带修复建议**的中文报告；再通过嘉立创EDA CLI 把其中的机械性修复落回工程，并复跑 DRC 验证。

## 3 分钟演示

![BoardCheck 终端演示](docs/assets/demo.png)

```bash
python scripts/demo.py            # 完整演示：审查 → DRC 对照 → 修复 → 复审 → DRC 复验
python scripts/demo.py --skip-drc # 没有编辑器环境时只跑文件侧
```

实测输出（NetBoard 副本，脚本自动复制，不碰夹具）：

```
② 体检  score = 91  findings = 3
③ 对照  DRC 警告 2 条：SHOWDANDLING / CHECKFLOATPIN；文件侧悬空引脚 1 / DRC 1
④ 修复  删除悬空导线组 + 补 2 个 No-Connect
⑤ 复审  score = 100  findings = 0
⑥ 复验  DRC 警告 0 条
```

分镜与录制命令见 [docs/video-storyboard.md](docs/video-storyboard.md)。

## 快速开始

```bash
# 环境：Python 3.10+，无需第三方依赖
python -m boardcheck inspect path/to/MyProject.eprj3 --json report.json --md report.md --html report.html
python -m boardcheck rules          # 查看全部规则
```

输出示例：

```
[boardcheck] BoardCheckFixture: score=72 error=2 warn=4 info=0
```

## 一键修复（默认只打印计划，不写文件）

```bash
python -m boardcheck fix path/to/MyProject.eprj3            # dry-run，看要改什么
python -m boardcheck fix path/to/MyProject.eprj3 --apply    # 真正写入（自动生成 .bak 备份）
```

当前支持两类**机械性**修复：

| 类型 | 对应规则 | 做什么 |
|---|---|---|
| `remove-dangling-wire` | SCH-009 | 删除悬空导线（WIRE 组 + LINE 段 + 挂在其上的网络名） |
| `mark-no-connect` | SCH-007 | 给悬空引脚补 `NO_CONNECT` 属性 |

实测（NetBoard 副本）：`score 91 → 100`，`findings 3 → 0`；
改完 `lceda-pro format validate` 通过，编辑器 DRC 从 2 条警告降到 **0**。

## 接入 Agent（MCP / Skill）

```json
{ "mcpServers": { "boardcheck": { "command": "python", "args": ["-m", "boardcheck", "mcp"] } } }
```

工具：`inspect_project` / `project_stats` / `list_rules`。仓库根另有 `SKILL.md`，可直接放进 Agent 的 skills 目录。
详见 [docs/mcp.md](docs/mcp.md)。

## 让报告“说人话”（可选，支持任意 OpenAI 兼容模型）

```bash
export BOARDCHECK_LLM_BASE_URL=https://api.deepseek.com/v1
export BOARDCHECK_LLM_API_KEY=sk-xxx
export BOARDCHECK_LLM_MODEL=deepseek-chat
python -m boardcheck explain path/to/MyProject.eprj3
```

没有配置模型时自动降级为确定性摘要（`mode=offline`），不影响规则与评分。
实测记录见 [docs/models.md](docs/models.md)。

## 规则（MVP，持续扩充）

| 规则 | 级别 | 维度 | 说明 | 修复方式 |
| --- | --- | --- | --- | --- |
| SCH-001 | error | 文档 | 器件缺 Designator | 手动/自动补 |
| SCH-002 | error | 文档 | 位号重复 | 手动重编号 |
| SCH-003 | warn | 文档 | 器件缺 Value | 手动/自动补 |
| SCH-004 | info | 采购 | 缺 Supplier Part（立创编号） | 手动补 |
| SCH-005 | warn | 文档 | 图页无器件 | 删除空页或补齐 |
| SCH-006 | error | 文档 | 工程没有原理图 | — |
| SCH-007 | warn | 电气 | 引脚悬空（未连线且未标 NC） | 补线或标 No-Connect |
| SCH-008 | warn | 电气 | 网络只有 1 个引脚 | 补另一端连接 |
| SCH-009 | warn | 电气 | 导线端点悬空 | 补连接或删线 |
| SCH-010 | warn | 电源 | 电源网络缺少去耦电容 | 补 100nF/1uF 到地 |
| PCB-004 | warn | 电源 | 电源走线偏细（< 12 mil） | 加宽或铺铜 |
| PCB-005 | warn | 可制造 | 走线窄于 4 mil | 提到工艺下限以上 |
| PCB-006 | error | 可制造 | 器件焊盘占位重叠 | 移开器件 |
| PCB-001 | error | 可制造 | PCB 无板框（layerId 11） | 手动绘制 |
| PCB-002 | warn | 可制造 | PCB 无器件（未导入变更） | 执行导入 |
| PCB-003 | warn | 可制造 | 工程没有 PCB | — |

## 测试案例

| # | 夹具 | 场景 | 预期 |
|---|---|---|---|
| 1 | `tests/fixtures/BoardCheckFixture` | 空工程（只有图框与空 PCB） | 6 条问题、score=72、退出码 0 |
| 2 | `tests/fixtures/BadBoard` | 问题板：重复位号 R1、空图页、无板框 | 6 条问题、score=67（含 2 条 error） |
| 3 | `tests/fixtures/GoodBoard` | 正常板：位号唯一、值/编号可解析、有板框、PCB 已导入 | 0 条问题、score=100、退出码 0 |
| 4 | `tests/fixtures/NetBoard` | 网表板：悬空引脚 + 单引脚网络 + 悬空导线 | 3 条 warn、score=91 |
| 5 | `tests/fixtures/RotBoard` | 旋转板：器件 90/180/270°，引脚坐标与编辑器一致 | 6 条悬空引脚 warn |
| 6 | `tests/fixtures/PowerBoard` | 电源板：VCC 有去耦、VDD 没有 | 1 条 SCH-010 warn、score=97 |
| 7 | `tests/fixtures/TraceBoard` | 走线板：电源线 6 mil、信号线 3 mil、两个器件重叠 | 1 error + 2 warn、score=86 |

运行：

```bash
python -m unittest discover -s tests -v
```

## 目录结构

```
boardcheck/
├── boardcheck/
│   ├── eprj3.py     # .eprj3 读取与建模（记录层 / 器件 / 网络 / PCB）
│   ├── rules.py     # 规则引擎（确定性、可单测）
│   ├── report.py    # JSON / Markdown 报告
│   └── cli.py       # 命令行入口
├── tests/           # 单元测试 + 真实工程夹具
└── docs/acceptance.md  # 目标验收表
```

## 设计取舍

- **只读优先**：审查阶段绝不写工程，避免“体检把板子改坏”。
- **确定性内核 + 可选 LLM**：规则引擎不依赖模型即可运行，测试可复现；模型只负责解释、排序与修复建议，接不上模型也能用。
- **模型可插拔**：任何 OpenAI 兼容端点均可接入，便于统计多厂商兼容性。
- **不重复造 DRC**：几何/电气规则交给 DRC，BoardCheck 只做 DRC 之上的“设计意图”层。

## 路线图

- [x] P0：`.eprj3` 解析、规则引擎骨架、报告输出、首个夹具与单测
- [x] P1：11 条规则、Markdown/HTML 报告、4 个夹具、CI
- [x] P2：MCP server + Agent Skill + 可插拔模型（离线降级）
- [x] P3：与编辑器 DRC 交叉验证、安全修复闭环
- [ ] P4：演示视频录制、README/验收表终稿、提交

## 许可

MIT