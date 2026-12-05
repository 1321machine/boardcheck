---
name: boardcheck
description: 审查嘉立创EDA专业版（EasyEDA Pro）.eprj3 工程，输出带位置与修复建议的中文设计问题报告；支持 CLI、MCP 与 Python 三种调用方式。当用户要求“检查/审查/评审这块板子”“看看原理图或 PCB 有没有问题”“生成设计体检报告”时使用。
---

# BoardCheck 使用说明（给 Agent）

BoardCheck 直接读取 `.eprj3` 文件夹工程的文本源码（`.esch2` / `.epcb2`），
重建「器件—引脚—导线—网络」模型，跑确定性规则，输出评分与问题清单。
**只读**：审查过程不会修改工程文件。

## 何时用

- 用户给了一个 `.eprj3` 工程，想知道有没有设计问题；
- 改完板子后想复核（改版前后对比）；
- 想在提交打样前做一次“人眼容易漏”的检查。

不适合：替代 DRC（几何/电气间距仍以 `lceda-pro` 的 DRC 为准）。

## 三种调用方式

### 1) 命令行（最快）

```bash
python -m boardcheck inspect <工程>.eprj3 --json report.json --md report.md --html report.html
```

退出码：`0` 正常；`2` 命中了 `--fail-on` 指定的级别（可用于 CI）。

### 2) MCP（Agent 原生）

```json
{
  "mcpServers": {
    "boardcheck": { "command": "python", "args": ["-m", "boardcheck", "mcp"] }
  }
}
```

工具：

| 工具 | 参数 | 返回 |
|---|---|---|
| `inspect_project` | `path`（必填）、`severity`、`rules` | 完整报告 JSON |
| `project_stats` | `path` | 工程结构统计 |
| `list_rules` | — | 规则清单 |
| `review_brief` | `path` | 一段可直接转述给用户的审查简报 |

### 3) Python

```python
from boardcheck import load_project
from boardcheck.rules import run_rules
from boardcheck.report import build_report

report = build_report(load_project(path), run_rules(load_project(path)))
```

### 4) 修复（可选，默认 dry-run）

```bash
python -m boardcheck fix <工程>.eprj3            # 只打印计划
python -m boardcheck fix <工程>.eprj3 --apply    # 写入并生成 .bak
```

只修两类机械问题：`remove-dangling-wire`（悬空导线）与 `mark-no-connect`（悬空引脚补 NC）。
改完建议用 `lceda-pro format validate --file <文件>` 校验，再复跑审查。

## 工作流建议

1. 先 `project_stats` 确认工程解析正确（图页数、器件数是否与用户描述一致）。
2. `inspect_project` 拿报告，按 `severity` 从 error 到 info 处理。
3. 每条问题都带 `location`（图页/PCB）、`refs`（位号或引脚）与 `fix`，直接引用给用户。
4. 需要复验时重新跑一次，比较 `score` 与 `findings` 数量变化。

## 结果解读

- `score`：100 分起扣，error −8、warn −3、info −1，最低 0。
- 规则前缀：`SCH-*` 原理图，`PCB-*` PCB。
- 维度：`electrical` / `power` / `manufacturability` / `supply` / `document`。
- 已知限制：
  - 引脚连通性只在“该页已有导线”时检查（避免刚摆器件就刷屏）；
  - 器件旋转/镜像的引脚坐标按符号几何换算，斜置器件暂不支持；
  - 不替代 DRC，也不做电气仿真。

## 常见问题

- `FileNotFoundError`：路径要指向 `.eprj3` 文件或工程目录（目录下须有同名 `.eprj3`）。
- 中文乱码：Windows 控制台用 UTF-8 读取（本项目 CLI 已 `reconfigure`）。
- 工程是 `.eprj` / `.eprj2`（单文件 SQLite）：先用嘉立创EDA 打开并另存为 `.eprj3`。