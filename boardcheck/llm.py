"""可选的 LLM 解释层。

规则引擎是确定性的，不依赖模型；这一层只负责把结构化报告"讲成人话"：
- 任何 OpenAI 兼容端点都能接（DeepSeek / 智谱 / 通义 / Moonshot / OpenAI / 本地 Ollama）；
- 没有配置模型时退化为确定性的离线摘要，保证工具永远可用、测试可复现。
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any

__all__ = ["LlmConfig", "config_from_env", "build_messages", "chat", "explain", "offline_summary"]

ENV_BASE_URL = "BOARDCHECK_LLM_BASE_URL"
ENV_API_KEY = "BOARDCHECK_LLM_API_KEY"
ENV_MODEL = "BOARDCHECK_LLM_MODEL"


@dataclass
class LlmConfig:
    base_url: str
    api_key: str
    model: str
    timeout: float = 60.0

    @property
    def endpoint(self) -> str:
        base = self.base_url.rstrip("/")
        if base.endswith("/chat/completions"):
            return base
        return base + "/chat/completions"


def config_from_env() -> LlmConfig | None:
    base = os.environ.get(ENV_BASE_URL)
    model = os.environ.get(ENV_MODEL)
    if not base or not model:
        return None
    return LlmConfig(base_url=base, api_key=os.environ.get(ENV_API_KEY, ""), model=model)


def _compact(report: dict[str, Any], limit: int = 40) -> dict[str, Any]:
    findings = report.get("findings", [])[:limit]
    return {
        "project": report.get("project", {}),
        "score": report.get("score"),
        "summary": report.get("summary", {}),
        "findings": [
            {
                "rule": f["rule"],
                "severity": f["severity"],
                "dimension": f["dimension"],
                "location": f["location"],
                "message": f["message"],
                "fix": f.get("fix"),
            }
            for f in findings
        ],
    }


def build_messages(report: dict[str, Any]) -> list[dict[str, str]]:
    system = (
        "你是一名资深硬件工程师，负责评审嘉立创EDA专业版工程。"
        "下面是一次自动化审查的结构化结果（JSON）。请用中文输出一份 300 字以内的评审结论："
        "1) 先给整体判断（能不能打样）；2) 按严重程度列出最该先改的 3 条，并说明为什么；"
        "3) 如果存在误报可能，明确指出是哪些规则、为什么。"
        "不要臆造报告里没有的器件或网络。"
    )
    return [
        {"role": "system", "content": system},
        {"role": "user", "content": json.dumps(_compact(report), ensure_ascii=False, indent=2)},
    ]


def chat(config: LlmConfig, messages: list[dict[str, str]]) -> str:
    payload = {
        "model": config.model,
        "messages": messages,
        "temperature": 0.2,
        "stream": False,
    }
    data = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        config.endpoint,
        data=data,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {config.api_key}",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=config.timeout) as resp:
            body = json.loads(resp.read().decode("utf-8", errors="replace"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:400]
        raise RuntimeError(f"模型接口返回 {exc.code}: {detail}") from exc
    try:
        return str(body["choices"][0]["message"]["content"])
    except (KeyError, IndexError, TypeError) as exc:
        raise RuntimeError(f"无法解析模型响应: {json.dumps(body, ensure_ascii=False)[:400]}") from exc


def offline_summary(report: dict[str, Any]) -> str:
    """没有模型时的确定性摘要。"""
    score = report.get("score")
    findings = report.get("findings", [])
    p = report.get("project", {})
    lines = [f"工程 {p.get('name', '?')} 得分 {score}/100，共 {len(findings)} 条问题。"]
    if not findings:
        lines.append("未发现规则级问题，可进入 DRC 与人工复核。")
        return "\n".join(lines)
    top = findings[:3]
    lines.append("优先处理：")
    for i, f in enumerate(top, 1):
        lines.append(f"{i}. [{f['severity']}] {f['title']} @ {f['location']}：{f['message']}")
    if len(findings) > 3:
        lines.append(f"其余 {len(findings) - 3} 条见报告。")
    return "\n".join(lines)


def explain(report: dict[str, Any], config: LlmConfig | None = None) -> dict[str, Any]:
    """返回 {mode, model, text}；模型不可用时自动降级为离线摘要。"""
    config = config or config_from_env()
    if config is None:
        return {"mode": "offline", "model": None, "text": offline_summary(report)}
    try:
        text = chat(config, build_messages(report))
        return {"mode": "llm", "model": config.model, "text": text}
    except Exception as exc:
        return {
            "mode": "offline-fallback",
            "model": config.model,
            "text": offline_summary(report) + f"\n\n（模型调用失败，已降级为离线摘要：{exc}）",
        }