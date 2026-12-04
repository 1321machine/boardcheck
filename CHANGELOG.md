# 更新记录

## v0.1.0 · 2026-12-04

首个可用版本。

### 能力
- 读取嘉立创EDA `.eprj3` 文件夹工程，重建「器件—引脚—导线—网络」模型；
- 13 条规则，覆盖电气 / 电源 / 可制造 / 文档 / 采购五个维度；
- 评分（100 起扣）+ 分级 + 定位 + 修复建议；
- 输出 JSON / Markdown / HTML 三种报告，支持 `--fail-on` 作为 CI 门禁；
- `fix`：悬空导线、悬空引脚（补 No-Connect），自动备份、幂等；
- `diff`：改版前后对比（已修复 / 新引入 / 分数变化）；
- `explain`：任意 OpenAI 兼容模型把报告讲成评审结论，无模型自动降级；
- `mcp`：零依赖 MCP server（stdio），提供 inspect_project / project_stats / list_rules；
- `scripts/verify_with_cli.py`：与 `lceda-pro` 编辑器 DRC 交叉验证。

### 质量
- 59 条单元测试，6 个真实工程夹具；
- GitHub Actions 在 Linux 上跑全部测试 + 5 个案例断言 + MCP 端到端；
- 与 DRC 对齐：`CHECKFLOATPIN` ↔ SCH-007，`SHOWDANDLING` ↔ SCH-009。

### 已知限制
- 仅支持 `.eprj3`；`.eprj` / `.eprj2` 需先另存；
- 不替代 DRC，不做电气仿真与 PCB 走线几何分析；
- 斜置（非 90° 倍数）器件的引脚坐标暂不保证。