from __future__ import annotations
from pathlib import Path
from datetime import datetime
import yaml

from .config import DEFAULT_CONFIG_PATH, EXAMPLE_CONFIG_PATH


def read_config_dict() -> dict:
    p = DEFAULT_CONFIG_PATH if DEFAULT_CONFIG_PATH.exists() else EXAMPLE_CONFIG_PATH
    if not p.exists():
        raise FileNotFoundError("config.example.yaml 也不存在")
    return yaml.safe_load(p.read_text(encoding="utf-8")) or {}


def write_config_dict(data: dict, backup: bool = True) -> Path:
    target = DEFAULT_CONFIG_PATH
    if backup and target.exists():
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        bak = target.with_name(f"config.{ts}.bak.yaml")
        bak.write_text(target.read_text(encoding="utf-8"), encoding="utf-8")
    target.write_text(
        yaml.safe_dump(data, allow_unicode=True, sort_keys=False, default_flow_style=False),
        encoding="utf-8",
    )
    return target


def test_llm(cfg_dict: dict) -> tuple[bool, str]:
    try:
        from openai import OpenAI
        provider = cfg_dict["llm"]["provider"]
        block = cfg_dict["llm"][provider]
        client = OpenAI(api_key=block["api_key"], base_url=block["base_url"])
        resp = client.chat.completions.create(
            model=block["model"],
            messages=[
                {"role": "system", "content": "你是助手。"},
                {"role": "user", "content": "回复'OK'两个字。"},
            ],
            max_tokens=10,
            temperature=0,
        )
        text = resp.choices[0].message.content or ""
        return True, f"模型 {block['model']} 响应：{text.strip()[:50]}"
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"


def test_image(cfg_dict: dict) -> tuple[bool, str]:
    try:
        provider = cfg_dict["image"]["provider"]
        if provider == "openai_dalle":
            block = cfg_dict["image"]["openai_dalle"]
            from openai import OpenAI
            client = OpenAI(api_key=block["api_key"], base_url=block.get("base_url") or None)
            client.models.list()
            return True, f"DALL-E key 有效，模型 {block['model']}"
        if provider == "tongyi":
            block = cfg_dict["image"]["tongyi"]
            import requests
            r = requests.get(
                "https://dashscope.aliyuncs.com/api/v1/services/aigc/text2image/image-synthesis",
                headers={"Authorization": f"Bearer {block['api_key']}"},
                timeout=10,
            )
            return r.status_code in (200, 400, 405), f"通义 endpoint 可达 (HTTP {r.status_code})"
        if provider == "kling":
            from .image_gen import make_kling_jwt
            import requests
            block = cfg_dict["image"]["kling"]
            ak = block.get("access_key", "")
            sk = block.get("secret_key", "")
            if not ak or not sk:
                return False, "缺 access_key 或 secret_key"
            base_url = (block.get("base_url") or "https://api-singapore.klingai.com").rstrip("/")
            token = make_kling_jwt(ak, sk, ttl_sec=300)
            r = requests.get(
                f"{base_url}/v1/images/generations/__probe__",
                headers={"Authorization": f"Bearer {token}"},
                timeout=10,
            )
            if r.status_code in (200, 400, 401, 403, 404):
                if r.status_code == 401:
                    return False, "Kling token 验证失败，AK/SK 不匹配 (HTTP 401)"
                return True, f"Kling endpoint 可达 (HTTP {r.status_code})，模型 {block.get('model', 'kling-v1-5')}"
            return False, f"Kling endpoint 异常 HTTP {r.status_code}: {r.text[:200]}"
        return True, f"provider={provider} 未实现连通性预检，将在实际生成时验证"
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"


def test_review(cfg_dict: dict) -> tuple[bool, str]:
    try:
        provider = cfg_dict["review"]["provider"]
        block = cfg_dict["review"][provider]
        if provider in ("openai_vision", "zhipu_glm4v"):
            from openai import OpenAI
            client = OpenAI(api_key=block["api_key"], base_url=block.get("base_url") or None)
            client.models.list()
            return True, f"{provider} key 有效，模型 {block['model']}"
        if provider == "claude_vision":
            import anthropic
            client = anthropic.Anthropic(api_key=block["api_key"])
            client.models.list()
            return True, f"Claude key 有效，模型 {block['model']}"
        return False, f"未知 provider: {provider}"
    except Exception as e:
        return False, f"{type(e).__name__}: {e}"
