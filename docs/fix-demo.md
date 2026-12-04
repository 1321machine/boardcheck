# 修复闭环实测记录

> 目标：证明 BoardCheck 不只会“报问题”，还能把机械性问题改掉，并用编辑器 DRC 复验。

## 输入

`tests/fixtures/NetBoard`（从 GoodBoard 复制后人为制造问题）：

- R1 的 1 脚上挂了一段悬空导线（另一端坐标 `240,600` 无任何连接）→ SCH-009；
- C1 的 2 脚既没连线、也没标 No-Connect → SCH-007；
- 上述悬空导线让 R1.1 看起来“连上了”，实际是单引脚网络 → SCH-008。

初始评分 **91 / 100**，3 条 warn；编辑器 DRC 报 2 条 warn
（`SHOWDANDLING` 悬空导线、`CHECKFLOATPIN` 悬空引脚）。

## 操作

```bash
python -m boardcheck fix <NetBoard> --apply
```

输出：

```
修复计划：
  - [remove-dangling-wire] Schematic1/P1: 删除悬空导线组 425b09333fc7b9fe
  - [mark-no-connect] Schematic1/P1: 给 R1.e7, C1.e10 补 No-Connect
[boardcheck] score 91 -> 100, findings 3 -> 0
```

修复策略：
1. 先删除悬空导线（WIRE 组、对应 LINE 段、挂在该组上的 `NET` 属性）；
2. **再**判断最终悬空引脚——因为删线会让 R1.1 也变成悬空，所以必须按“删线后”的连通性计算；
3. 给最终悬空引脚补 `NO_CONNECT` 属性（与编辑器里点“不连接”等价），坐标为引脚绝对坐标；
4. 改前生成 `.bak` 备份。

## 复验

| 检查 | 修复前 | 修复后 |
|---|---|---|
| BoardCheck 评分 | 91 | **100** |
| BoardCheck 问题数 | 3 | **0** |
| `lceda-pro format validate` | — | `value.ok: true`（320 条记录） |
| 编辑器 DRC 警告 | 2（SHOWDANDLING + CHECKFLOATPIN） | **0** |
| 画布器件数 vs 文件器件数 | 3 / 3 | 3 / 3 |

## 幂等性

再次运行 `fix` 不会产生任何计划（`[]`），已由 `tests/test_fixers.py::test_fix_is_idempotent` 覆盖。

## 边界

- 只做“机械性、可判定”的修复；不改电路拓扑、不改器件型号、不猜参数；
- 位号重复、缺 Value 这类需要设计意图的问题，只给建议，不自动改；
- 所有修改都落在 `.esch2` 文本上，可 diff、可回滚。