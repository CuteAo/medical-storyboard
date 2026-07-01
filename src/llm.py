from __future__ import annotations
import json
import re
import logging
from typing import Any
from openai import OpenAI
from tenacity import retry, stop_after_attempt, wait_exponential

from .config import LLMConfig

logger = logging.getLogger(__name__)


class LLMClient:
    def __init__(self, cfg: LLMConfig):
        self.cfg = cfg
        self._client = OpenAI(api_key=cfg.api_key, base_url=cfg.base_url)

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(multiplier=2, min=2, max=20),
        reraise=True,
    )
    def chat(
        self,
        system: str,
        user: str,
        temperature: float | None = None,
        max_tokens: int | None = None,
        json_mode: bool = False,
    ) -> str:
        kwargs: dict[str, Any] = {
            "model": self.cfg.model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": temperature if temperature is not None else self.cfg.temperature,
            "max_tokens": max_tokens or self.cfg.max_tokens,
        }
        if json_mode:
            kwargs["response_format"] = {"type": "json_object"}

        logger.info(f"LLM call: model={self.cfg.model} json_mode={json_mode}")
        resp = self._client.chat.completions.create(**kwargs)
        return resp.choices[0].message.content or ""

    def chat_json(self, system: str, user: str, **kwargs) -> dict:
        for attempt in range(3):
            try:
                text = self.chat(system, user, json_mode=True, **kwargs)
            except Exception:
                text = self.chat(system, user, json_mode=False, **kwargs)
            if text and text.strip():
                return parse_json_response(text)
            logger.warning(f"LLM 返回空响应，重试 ({attempt + 1}/3)")
        raise ValueError("模型连续 3 次返回空响应，请检查 API 配置或更换模型")


def _fix_json(text: str) -> str:
    # 去掉行尾注释 // ...
    text = re.sub(r'//[^\n]*', '', text)
    # 去掉尾随逗号: ,} 或 ,]
    text = re.sub(r',\s*([}\]])', r'\1', text)
    # 修复缺少逗号: "xxx"\n"yyy" → "xxx",\n"yyy"
    text = re.sub(r'(")\s*\n(\s*")', r'\1,\n\2', text)
    # 修复缺少逗号: }\n{ 或 ]\n{ 或 数字\n"
    text = re.sub(r'(\})\s*\n(\s*\{)', r'\1,\n\2', text)
    text = re.sub(r'(\])\s*\n(\s*\{)', r'\1,\n\2', text)
    text = re.sub(r'(\d)\s*\n(\s*")', r'\1,\n\2', text)
    # 补全未闭合的括号
    opens = text.count('{') - text.count('}')
    if opens > 0:
        text += '}' * opens
    opens = text.count('[') - text.count(']')
    if opens > 0:
        text += ']' * opens
    return text


def _recover_truncated_array(text: str, array_key: str) -> str | None:
    """模型输出被截断在数组中间时，截掉不完整的尾部元素，闭合数组与外层对象。"""
    m = re.search(rf'"{array_key}"\s*:\s*\[', text)
    if not m:
        return None
    array_start = m.end()  # [ 之后的位置

    in_string = False
    escape = False
    brace_depth = 0
    last_complete_end = -1  # 最后一个完整对象 } 之后的位置

    for i in range(array_start, len(text)):
        ch = text[i]
        if escape:
            escape = False
            continue
        if in_string:
            if ch == '\\':
                escape = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
            continue
        if ch == '{':
            brace_depth += 1
        elif ch == '}':
            brace_depth -= 1
            if brace_depth == 0:
                last_complete_end = i + 1
        elif ch == ']' and brace_depth == 0:
            return None  # 数组本来就是完整闭合的

    if last_complete_end < 0:
        return None

    recovered = text[:last_complete_end] + "]"
    # 闭合外层对象
    opens = recovered.count('{') - recovered.count('}')
    if opens > 0:
        recovered += '}' * opens
    return recovered


def parse_json_response(text: str) -> dict:
    text = text.strip()
    if text.startswith("```"):
        m = re.match(r"^```(?:json)?\s*\n?(.*?)\n?```\s*$", text, re.DOTALL)
        if m:
            text = m.group(1).strip()

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass

    m = re.search(r"\{.*\}", text, re.DOTALL)
    raw = m.group(0) if m else text
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        pass
    fixed = _fix_json(raw)
    try:
        return json.loads(fixed)
    except json.JSONDecodeError:
        pass
    # 截断恢复：尝试常见数组键名
    for key in ("shots", "chapters", "items", "list", "data"):
        recovered = _recover_truncated_array(text, key)
        if recovered:
            try:
                result = json.loads(recovered)
                logger.warning(f"JSON 被模型截断，已恢复 {len(result.get(key, []))} 个 {key}")
                return result
            except json.JSONDecodeError:
                continue
    raise ValueError(f"无法从模型响应中解析 JSON（可能被截断）\n原始响应: {text[:500]}")


def render_prompt(template: str, variables: dict[str, Any]) -> str:
    rendered = template
    for k, v in variables.items():
        if isinstance(v, (dict, list)):
            v = json.dumps(v, ensure_ascii=False, indent=2)
        rendered = rendered.replace("{" + k + "}", str(v))
    return rendered
