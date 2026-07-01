from __future__ import annotations
import base64
import logging
from pathlib import Path
from openai import OpenAI
from tenacity import retry, stop_after_attempt, wait_exponential

from .config import ReviewConfig
from .llm import parse_json_response

logger = logging.getLogger(__name__)


def _b64_image(path: Path) -> str:
    return base64.b64encode(path.read_bytes()).decode("ascii")


class VisionReviewer:
    def __init__(self, cfg: ReviewConfig):
        self.cfg = cfg

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=2, max=15), reraise=True)
    def review(self, system: str, user_text: str, image_path: Path) -> dict:
        if self.cfg.provider == "openai_vision":
            return self._openai_vision(system, user_text, image_path)
        if self.cfg.provider == "claude_vision":
            return self._claude_vision(system, user_text, image_path)
        if self.cfg.provider == "zhipu_glm4v":
            return self._zhipu_glm4v(system, user_text, image_path)
        raise ValueError(f"未知的审查后端: {self.cfg.provider}")

    def _openai_vision(self, system: str, user_text: str, image_path: Path) -> dict:
        client = OpenAI(api_key=self.cfg.api_key, base_url=self.cfg.base_url or None)
        b64 = _b64_image(image_path)
        resp = client.chat.completions.create(
            model=self.cfg.model,
            messages=[
                {"role": "system", "content": system},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": user_text},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/png;base64,{b64}"},
                        },
                    ],
                },
            ],
            response_format={"type": "json_object"},
            temperature=0.1,
            max_tokens=2048,
        )
        return parse_json_response(resp.choices[0].message.content or "")

    def _claude_vision(self, system: str, user_text: str, image_path: Path) -> dict:
        import anthropic

        client = anthropic.Anthropic(api_key=self.cfg.api_key)
        b64 = _b64_image(image_path)
        resp = client.messages.create(
            model=self.cfg.model,
            max_tokens=2048,
            system=system,
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {
                                "type": "base64",
                                "media_type": "image/png",
                                "data": b64,
                            },
                        },
                        {"type": "text", "text": user_text},
                    ],
                }
            ],
        )
        text = resp.content[0].text if resp.content else ""
        return parse_json_response(text)

    def _zhipu_glm4v(self, system: str, user_text: str, image_path: Path) -> dict:
        client = OpenAI(api_key=self.cfg.api_key, base_url=self.cfg.base_url)
        b64 = _b64_image(image_path)
        resp = client.chat.completions.create(
            model=self.cfg.model,
            messages=[
                {"role": "system", "content": system},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": user_text},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/png;base64,{b64}"},
                        },
                    ],
                },
            ],
            temperature=0.1,
            max_tokens=2048,
        )
        return parse_json_response(resp.choices[0].message.content or "")
