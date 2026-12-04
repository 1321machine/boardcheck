# 多模型兼容性验证记录

赛事评分对“实测通过不同模型厂商”有额外加分。本表只记录**真实跑过**的组合，
每条都要附：模型名与版本、调用方式、样例工程、预期结果、实际结果。

## 统一测试方法

同一份报告输入（`tests/fixtures/BadBoard`，6 条问题，score=67），
同一条提示词（`boardcheck/llm.py::build_messages`），比较输出是否满足：

1. 给出整体判断（能否打样）；
2. 点出“位号重复”“无板框”这两类问题；
3. 不臆造报告里不存在的器件/网络；
4. 300 字以内、中文。

运行命令：

```bash
# OpenAI 兼容端点通用
export BOARDCHECK_LLM_BASE_URL=<base_url>
export BOARDCHECK_LLM_API_KEY=<key>
export BOARDCHECK_LLM_MODEL=<model>
python -m boardcheck explain tests/fixtures/BadBoard/BadBoard.eprj3
```

## 验证记录

| # | 厂商 | 模型（版本） | 日期 | 结果 | 备注 |
|---|---|---|---|---|---|
| 1 | — | — | — | 待测 | 需要 API Key |
| 2 | — | — | — | 待测 | |
| 3 | — | — | — | 待测 | |

> 未接入真实模型时，工具自动降级为离线摘要（`mode=offline`），报告与规则结果不受影响。
> 离线路径已有 7 条单测覆盖（`tests/test_llm.py`，含本地 mock 端点）。