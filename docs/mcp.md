# 在 Agent 平台接入 BoardCheck

## 1. Claude Code / DSH / 其他 MCP 客户端

仓库自带 stdio MCP server，无需额外依赖：

```json
{
  "mcpServers": {
    "boardcheck": {
      "command": "python",
      "args": ["-m", "boardcheck", "mcp"],
      "cwd": "<repo 路径>"
    }
  }
}
```

启动后可用工具：

| 工具 | 说明 |
|---|---|
| `inspect_project` | 审查工程，返回完整报告 |
| `project_stats` | 只读结构统计 |
| `list_rules` | 规则清单 |
| `review_brief` | 面向人/AI 的审查简报（结论 + 分级 + 下一步） |

自检（不依赖任何客户端）：

```bash
echo '{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}' | python -m boardcheck mcp
```

## 2. Skill 方式

把仓库根的 `SKILL.md` 放进 Agent 的 skills 目录即可（Claude Code: `~/.claude/skills/boardcheck/SKILL.md`）。
Skill 里写明了何时调用、三种接入方式与结果解读。

## 3. 与嘉立创EDA CLI 的关系

- BoardCheck 读文件，不依赖编辑器；
- 需要复跑 DRC / 导出 Gerber / 回写修复时，再由 Agent 调用 `lceda-pro invoke`；
- 两者组合的推荐顺序：

```
boardcheck inspect  →  定位问题  →  lceda-pro invoke 修复/复验  →  boardcheck inspect 复跑
```

## 4. 模型接入（后续）

P2 会加一层可选的 LLM 解释器：把结构化报告喂给模型，生成自然语言评审意见与修复方案。
模型通过 OpenAI 兼容端点接入（DeepSeek / 智谱 / 通义 / OpenAI / 本地 Ollama 均可），
规则引擎本身不依赖模型，离线可跑、测试可复现。