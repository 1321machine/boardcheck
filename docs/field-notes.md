# 开发笔记：与嘉立创EDA CLI / .eprj3 打交道时踩到的坑

> 这些结论都来自本项目的真实调用，不是文档转述。记录在此，方便复现与评审核对。

## 1. 器件属性有两层，`COMPONENT` 上的常是 null

`.esch2` 里 `COMPONENT` 的 `ATTR` 中 `Value`、`Supplier Part` 往往是 `null`，含义是“沿用器件定义”。
真实值在同一个文件里 `docType=DEVICE` 文档的 `META.attributes`：

```json
{"LCSC Part Name":"1kΩ ±1% 100mW 厚膜电阻","Supplier Part":"C21190","Value":"1kΩ",...}
```

**结论**：审查必须先按 `COMPONENT.attrs.DeviceName.uuid` 找回 DEVICE 文档再取值，否则会对真实工程大面积误报。
本项目实现见 `boardcheck/eprj3.py::Component._effective`。

## 2. 打开工程会“自动长出一块板”，`createBoard()` 会再造一块

对一个刚创建的 `.eprj3`：

- `open --path` 之后工程树里已经有 `Board1 / Schematic1 / PCB1`；
- 此时再调 `dmt_Board.createBoard()` 会新增 `Board1_1 / Schematic1 / PCB1_1`；
- 两个原理图**同名** `Schematic1`，随后 `sch_SourcePrimitiveComponent.add({schematicName:'Schematic1'})`
  直接报 `INTERNAL_ERROR: 原理图名称不唯一`。

**结论**：CLI 放置器件前先轮询 `getAllBoardsInfo()` 复用已有板，不要盲目 `createBoard()`；
遇到同名文档只能重建工程。实现见 `lceda-cli/build-goodboard3.js`。

## 3. API 拒绝重复位号，坏夹具得从文件侧构造

`sch_SourcePrimitiveComponent.add` 对重复 `designator` 返回 `DUPLICATE_DESIGNATOR`，
所以“重复位号”这类问题无法用 API 摆出来。可行做法：

1. 正常放两个器件；
2. 关闭会话后直接改 `.esch2` 里那条 `ATTR` 的 `value`（只改值，不动 `id`/`ticket`）；
3. `lceda-pro format validate --file <path>` 校验（本项目实测 `value.ok:true`）；
4. 重新 `open` 仍能正常加载。

**结论**：`.eprj3` 的双向同步 + `format validate` 足以支撑“文件级夹具”，
这也是文档 Workflow B 的用法。

## 4. 板框是 `layerId: 11`，API 侧同一个枚举值

PCB 里板框是 `POLY` 记录、`layerId=11`；API 侧 `EPCB_LayerId.BOARD_OUTLINE = 11`，
可用 `pcb_MathPolygon.createPolygon([x,y,'L',...])` + `pcb_PrimitivePolyline.create('', 11, poly, width, locked)` 生成。

## 5. DRC 的规则名可以直接对表

原理图 DRC（`eda.sch_Drc.check(true, false, true)`）返回的条目里，`message` 是一段 JSON 字符串，
其中 `rule` 字段就是规则名，例如 `CHECKFLOATPIN`（悬空引脚）、`SHOWDANDLING`（悬空导线）。
把它们解析出来后，可以直接与 BoardCheck 的 `SCH-007` / `SCH-009` 对齐：

```json
{"type":"warn","rule":"CHECKFLOATPIN","primitives":[{"designator":"C1","name":"2"}]}
```

实测（`scripts/verify_with_cli.py`）：NetBoard 的悬空引脚数，文件侧 = 1、DRC = 1；
器件数文件侧 = 3、画布 = 3（画布统计要过滤掉 `getState_ComponentType()==='sheet'` 的图框）。

## 6. 其它环境事实

- 客户端 `V4.1.123` 起 CLI 可用；在线模式禁止本地工程文件，需切到半离线（`mode switch` 或 `config.json.type`）。
- Windows 控制台默认 GBK，CLI 的中文 JSON 需按 UTF-8 读，Python 侧用 `sys.stdout.reconfigure(encoding='utf-8')`。
- PowerShell 捕获该程序 stdout 需 `| Out-String` 或 `Start-Process -RedirectStandardOutput`。
## 7. 旋转角的真实语义（与文档描述不一致）

文档说“文件里的 rotation = (360 - API 角度) % 360”，但 v4.1.123 实测**文件里存的就是 API 角度**（逆时针）：

| API 放置 rotation | 文件 rotation | 编辑器引脚坐标（R 器件，pin2 在 +x） |
|---|---|---|
| 90 | 90 | pin2 → (700, **420**) |
| 180 | 180 | pin2 → (780, 400) |
| 270 | 270 | pin2 → (900, **380**) |

按 `(360 - rotation)` 换算会把 90° 与 270° 的引脚算反（表现为“悬空引脚”误报）。
正确做法是直接用文件里的 rotation 做逆时针旋转；镜像先翻 x 再旋转。

验证方式：`tests/fixtures/RotBoard` + `tests/test_eprj3.py::TestRotatedPins`，
期望值取自 `sch_SourcePin.getGeometry`。

## 8. 引脚编号在 ATTR 里，不在 PIN 记录里

`PIN` 记录只有坐标/长度/方向，编号（"1"/"2"）在挂在引脚上的属性里：

```json
{"type":"ATTR","id":"e5"}||{"parentId":"e3","key":"Pin Number","value":"2",...}
```

解析后报告里才能显示 `R1.2` 而不是 `R1.e3`。