# 架构说明

## 数据流

```
.eprj3 工程
   │  sch/<原理图>/<图页>.esch2      pcb/<PCB>.epcb2
   ▼
[记录层] Record.parse_line     每行 {"type":...}||{...}|
   ▼
[文档层] Document              按 DOCHEAD 的 docType 分组（SYMBOL/FOOTPRINT/DEVICE/SCH_PAGE/PCB）
   ▼
[模型层] Project → Schematic → Page → Component → Pin
                              └→ Wire（WIRE 组 + LINE 段 + NET 属性）
   ▼
[网表层] nets.build_nets       并查集：端点坐标重合即连通；NC 引脚不参与组网
   ▼
[规则层] rules.run_rules       12 条规则 → Finding(rule, severity, location, refs, fix)
   ▼
[输出层] report                 JSON / Markdown / HTML / explain（模型可选）/ diff（改版对比）
   ▼
[修复层] fixers                文件级机械修复 + .bak 备份 + 幂等
```

## 模块职责

| 模块 | 职责 | 关键实现 |
|---|---|---|
| `eprj3.py` | 读文件、建模型 | 记录切分、器件属性回退（`COMPONENT.attrs` → `DEVICE.META.attributes`）、引脚坐标换算 |
| `nets.py` | 网表重建 | 并查集、端点精确匹配、NC 过滤 |
| `rules.py` | 规则引擎 | 每条规则独立函数，单条失败不影响整体 |
| `report.py` | 报告与对比 | JSON/MD/HTML、`diff_reports` |
| `fixers.py` | 自动修复 | dry-run 计划、文件改写、备份、幂等 |
| `llm.py` | 解释层 | OpenAI 兼容 + 离线降级 |
| `mcp_server.py` | Agent 接入 | 手写 JSON-RPC 2.0 stdio，零依赖 |

## 三个关键设计决策

1. **不重复造 DRC**
   DRC 已经覆盖几何/电气间距。BoardCheck 只做「DRC 之上」的设计意图层：位号、值、采购编号、
   悬空引脚、单端网络、悬空导线、板框完整性。规则命名与 DRC 的 `CHECKFLOATPIN` / `SHOWDANDLING` 对齐，
   方便交叉验证。

2. **确定性与模型解耦**
   规则引擎不依赖任何模型，测试可复现；模型只负责把结构化报告讲成人话。没有 Key、断网、
   接口报错时都自动降级，工具永远可用。这也是「多厂商兼容」加分项的基础——换模型不影响主流程。

3. **只读优先，修复可逆**
   审查阶段绝不写工程；修复只做机械性、可判定的两类改动，改前备份、改后幂等，
   不做电路拓扑与器件选型的猜测。

## 关键边界与限制

- 引脚坐标按符号几何 + 器件旋转/镜像换算，斜置（非 90° 倍数）器件暂不保证；
- 连通性只在「该页已有导线」时检查，避免刚摆器件就刷屏；
- 只支持 `.eprj3` 文件夹工程；`.eprj` / `.eprj2` 需先在客户端另存为 `.eprj3`；
- 不替代 DRC、不做电气仿真、不做 PCB 走线几何分析（后续版本）。

## 扩展一条规则的成本

```python
def _rule_sch_xxx(project): ...
Rule("SCH-010", "标题", "electrical", _rule_sch_xxx, "说明")
```

加进 `RULES` 即出现在 CLI / MCP / 报告 / CI 全部出口，无需改其它模块。