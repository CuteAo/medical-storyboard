from __future__ import annotations
import base64
import hashlib
import hmac
import json as _json
import logging
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Callable

import requests
from openai import OpenAI
from tenacity import retry, stop_after_attempt, wait_exponential

from .config import ImageConfig

logger = logging.getLogger(__name__)


def _b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


class KlingFatalError(RuntimeError):
    """Kling 致命错误（余额/鉴权类问题）—— tenacity 不应重试"""
    pass


def make_kling_jwt(access_key: str, secret_key: str, ttl_sec: int = 1800) -> str:
    """生成 Kling AI 的 JWT Token（HS256）"""
    header = {"alg": "HS256", "typ": "JWT"}
    payload = {
        "iss": access_key,
        "exp": int(time.time()) + ttl_sec,
        "nbf": int(time.time()) - 5,
    }
    h = _b64url(_json.dumps(header, separators=(",", ":")).encode("utf-8"))
    p = _b64url(_json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    msg = f"{h}.{p}".encode("ascii")
    sig = _b64url(hmac.new(secret_key.encode("utf-8"), msg, hashlib.sha256).digest())
    return f"{h}.{p}.{sig}"


class ImageGenerator:
    def __init__(self, cfg: ImageConfig):
        self.cfg = cfg
        self._impl: Callable[[str, str, Path], Path] = self._select_impl()

    def _select_impl(self) -> Callable[[str, str, Path], Path]:
        provider = self.cfg.provider
        if provider == "openai_dalle":
            return self._gen_openai_dalle
        if provider == "tongyi":
            return self._gen_tongyi
        if provider == "jimeng":
            return self._gen_jimeng
        if provider == "kling":
            return self._gen_kling
        if provider == "custom_url":
            return self._gen_custom_url
        raise ValueError(f"未知的图片后端: {provider}")

    def generate_one(self, positive_prompt: str, negative_prompt: str, out_path: Path) -> Path:
        out_path.parent.mkdir(parents=True, exist_ok=True)
        return self._impl(positive_prompt, negative_prompt, out_path)

    def generate_batch(
        self,
        items: list[tuple[str, str, Path]],
        on_progress: Callable[[int, int, Path | None, Exception | None], None] | None = None,
    ) -> dict[Path, Exception | None]:
        results: dict[Path, Exception | None] = {}
        total = len(items)
        done = 0
        with ThreadPoolExecutor(max_workers=self.cfg.parallel) as pool:
            futures = {
                pool.submit(self._safe_generate, p, n, op): op
                for (p, n, op) in items
            }
            for fut in as_completed(futures):
                op = futures[fut]
                done += 1
                exc = fut.exception()
                results[op] = exc
                if on_progress:
                    on_progress(done, total, op if exc is None else None, exc)
        return results

    def _safe_generate(self, p: str, n: str, op: Path) -> Path:
        try:
            return self.generate_one(p, n, op)
        except Exception as e:
            logger.exception(f"生成失败 {op}: {e}")
            raise

    @staticmethod
    def _save_with_prompt(data: bytes, out: Path, prompt: str) -> Path:
        """把图片字节流以 PNG 写出，并把 prompt 嵌进 PNG tEXt 块。"""
        from io import BytesIO
        from PIL import Image, PngImagePlugin
        out.parent.mkdir(parents=True, exist_ok=True)
        img = Image.open(BytesIO(data))
        info = PngImagePlugin.PngInfo()
        info.add_text("ms_prompt", prompt or "")
        img.save(out, "PNG", pnginfo=info)
        return out

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=2, max=15), reraise=True)
    def _gen_openai_dalle(self, positive: str, negative: str, out: Path) -> Path:
        client = OpenAI(api_key=self.cfg.api_key, base_url=self.cfg.base_url or None)
        full_prompt = positive
        if negative:
            full_prompt = f"{positive}\n\nAvoid: {negative}"
        resp = client.images.generate(
            model=self.cfg.model,
            prompt=full_prompt[:4000],
            size=self.cfg.size,
            quality=self.cfg.quality,
            style=self.cfg.style,
            n=1,
            response_format="b64_json",
        )
        b64 = resp.data[0].b64_json
        return self._save_with_prompt(base64.b64decode(b64), out, positive)

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=2, max=15), reraise=True)
    def _gen_tongyi(self, positive: str, negative: str, out: Path) -> Path:
        endpoint = "https://dashscope.aliyuncs.com/api/v1/services/aigc/text2image/image-synthesis"
        headers = {
            "Authorization": f"Bearer {self.cfg.api_key}",
            "X-DashScope-Async": "enable",
            "Content-Type": "application/json",
        }
        payload = {
            "model": self.cfg.model,
            "input": {"prompt": positive[:800], "negative_prompt": negative[:500]},
            "parameters": {"size": self.cfg.size, "n": 1},
        }
        r = requests.post(endpoint, json=payload, headers=headers, timeout=30)
        r.raise_for_status()
        task_id = r.json()["output"]["task_id"]

        for _ in range(60):
            time.sleep(3)
            qr = requests.get(
                f"https://dashscope.aliyuncs.com/api/v1/tasks/{task_id}",
                headers={"Authorization": f"Bearer {self.cfg.api_key}"},
                timeout=30,
            )
            qr.raise_for_status()
            data = qr.json()
            status = data["output"]["task_status"]
            if status == "SUCCEEDED":
                url = data["output"]["results"][0]["url"]
                img = requests.get(url, timeout=60).content
                return self._save_with_prompt(img, out, positive)
            if status == "FAILED":
                raise RuntimeError(f"通义万相任务失败: {data}")
        raise TimeoutError("通义万相任务超时")

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=2, max=15), reraise=True)
    def _gen_jimeng(self, positive: str, negative: str, out: Path) -> Path:
        """火山引擎 ARK 图片生成（OpenAI 兼容）。需用 doubao-seedream-* 等图片模型，不能用视频模型 seedance。"""
        base_url = (self.cfg.base_url or "https://ark.cn-beijing.volces.com/api/v3").rstrip("/")
        if "/api/v3" in base_url:
            base_url = base_url.split("/api/v3")[0] + "/api/v3"
        else:
            base_url = base_url.rstrip("/")

        if "seedance" in (self.cfg.model or "").lower():
            raise ValueError(
                f"模型 {self.cfg.model} 是视频生成模型（seedance），不能用于图片生成。"
                "请换成图片模型，如 doubao-seedream-3-0-t2i-250415"
            )

        # seedream 至少 3,686,400 像素（约 1920²）。size 不够时按比例放大
        size = self.cfg.size or "2560x1440"
        try:
            sw, sh = (int(x) for x in size.lower().split("x"))
            if sw * sh < 3_686_400:
                ratio = sw / sh
                if ratio > 1:
                    sw_new = 2560
                    sh_new = max(1440, round(2560 / ratio))
                else:
                    sh_new = 2560
                    sw_new = max(1440, round(2560 * ratio))
                logger.warning(
                    f"size {size} 像素 {sw*sh} 低于 seedream 最低要求 3,686,400，自动放大至 {sw_new}x{sh_new}"
                )
                size = f"{sw_new}x{sh_new}"
        except Exception:
            size = "2560x1440"

        endpoint = f"{base_url}/images/generations"
        headers = {
            "Authorization": f"Bearer {self.cfg.api_key}",
            "Content-Type": "application/json",
        }
        full_prompt = positive
        if negative:
            full_prompt = f"{positive}\n\nAvoid: {negative}"
        payload = {
            "model": self.cfg.model,
            "prompt": full_prompt[:2500],
            "size": size,
            "response_format": "url",
            "n": 1,
        }
        logger.info(f"ARK 图片请求 → {endpoint} model={self.cfg.model}")
        r = requests.post(endpoint, json=payload, headers=headers, timeout=180)
        if r.status_code != 200:
            raise RuntimeError(f"ARK/jimeng HTTP {r.status_code}: {r.text[:500]}")
        data = r.json()
        items = data.get("data") or []
        if not items:
            raise RuntimeError(f"ARK/jimeng 返回无图片: {str(data)[:500]}")
        item = items[0]
        if item.get("b64_json"):
            return self._save_with_prompt(base64.b64decode(item["b64_json"]), out, positive)
        if item.get("url"):
            img = requests.get(item["url"], timeout=120).content
            return self._save_with_prompt(img, out, positive)
        raise RuntimeError(f"ARK/jimeng 返回格式未知: {list(item.keys())}")

    @retry(
        stop=stop_after_attempt(3),
        wait=wait_exponential(min=2, max=15),
        retry=lambda rs: not isinstance(rs.outcome.exception(), KlingFatalError),
        reraise=True,
    )
    def _gen_kling(self, positive: str, negative: str, out: Path) -> Path:
        extra = self.cfg.extra
        access_key = extra.get("access_key", "")
        secret_key = extra.get("secret_key", "")
        if not access_key or not secret_key:
            raise ValueError("Kling 配置缺 access_key 或 secret_key")
        base_url = (extra.get("base_url") or "https://api-singapore.klingai.com").rstrip("/")
        model = self.cfg.model or "kling-v1-5"
        aspect_ratio = extra.get("aspect_ratio", "16:9")
        image_count = int(extra.get("image_count", 1))

        token = make_kling_jwt(access_key, secret_key, ttl_sec=1800)
        headers = {
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
        }

        body: dict = {
            "model_name": model,
            "prompt": positive[:2500],
            "n": image_count,
            "aspect_ratio": aspect_ratio,
        }
        if negative:
            body["negative_prompt"] = negative[:2500]

        create_url = f"{base_url}/v1/images/generations"
        logger.info(f"Kling 创建任务 → {create_url} model={model} ar={aspect_ratio}")
        r = requests.post(create_url, json=body, headers=headers, timeout=30)
        if r.status_code != 200:
            try:
                err = r.json()
                code = err.get("code")
                msg = err.get("message", "")
                if code == 1102 or "balance" in msg.lower():
                    raise KlingFatalError(
                        "Kling 账户余额不足，请到 https://app.klingai.com 充值，"
                        "或换其它图片 provider（openai_dalle/tongyi）"
                    )
                if code in (1001, 1002, 1003) or r.status_code == 401:
                    raise KlingFatalError(f"Kling 鉴权失败 (code={code}): {msg}")
            except (ValueError, KeyError):
                pass
            raise RuntimeError(f"Kling 创建任务 HTTP {r.status_code}: {r.text[:300]}")
        data = r.json()
        if data.get("code") not in (0, "0"):
            raise RuntimeError(f"Kling 创建任务失败: {data}")
        task_id = data["data"]["task_id"]
        logger.info(f"Kling 任务创建成功 task_id={task_id}")

        query_url = f"{base_url}/v1/images/generations/{task_id}"
        deadline = time.time() + 360
        while time.time() < deadline:
            time.sleep(5)
            qr = requests.get(query_url, headers=headers, timeout=30)
            if qr.status_code != 200:
                logger.warning(f"Kling 轮询返回 HTTP {qr.status_code}")
                continue
            qdata = qr.json()
            if qdata.get("code") not in (0, "0"):
                raise RuntimeError(f"Kling 查询返回错误: {qdata}")
            task = qdata.get("data", {})
            status = task.get("task_status")
            if status == "succeed":
                images = task.get("task_result", {}).get("images") or []
                if not images:
                    raise RuntimeError(f"Kling 成功但未返回图片: {qdata}")
                url = images[0].get("url")
                logger.info(f"Kling 任务完成，下载图片 → {out.name}")
                img = requests.get(url, timeout=120).content
                return self._save_with_prompt(img, out, positive)
            if status == "failed":
                raise RuntimeError(f"Kling 任务失败: {task.get('task_status_msg', qdata)}")
            logger.debug(f"Kling 任务进行中 status={status}")
        raise TimeoutError(f"Kling 任务超时（6 分钟） task_id={task_id}")

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(min=2, max=15), reraise=True)
    def _gen_custom_url(self, positive: str, negative: str, out: Path) -> Path:
        endpoint = self.cfg.extra["endpoint"]
        template = dict(self.cfg.extra.get("request_template", {}))
        for k, v in list(template.items()):
            if isinstance(v, str):
                template[k] = v.replace("{prompt}", positive).replace("{negative}", negative)
        headers = {"Content-Type": "application/json"}
        if self.cfg.api_key:
            headers["Authorization"] = f"Bearer {self.cfg.api_key}"
        r = requests.post(endpoint, json=template, headers=headers, timeout=120)
        r.raise_for_status()
        data = r.json()
        if "image_b64" in data:
            return self._save_with_prompt(base64.b64decode(data["image_b64"]), out, positive)
        if "image_url" in data:
            img = requests.get(data["image_url"], timeout=60).content
            return self._save_with_prompt(img, out, positive)
        raise RuntimeError(f"自定义 API 返回格式未知: {list(data.keys())}")


def read_image_prompt(path: Path) -> str | None:
    """读出图片中存的 prompt（如果有）。无元数据返回 None。"""
    try:
        from PIL import Image
        with Image.open(path) as img:
            txt = img.info.get("ms_prompt")
            if txt is not None:
                return str(txt)
            text_attr = getattr(img, "text", None)
            if isinstance(text_attr, dict):
                v = text_attr.get("ms_prompt")
                if v is not None:
                    return str(v)
    except Exception:
        pass
    return None


def make_grid(images: list[Path], out_path: Path, columns: int = 5, padding: int = 8) -> Path:
    from PIL import Image, ImageDraw, ImageFont

    if not images:
        raise ValueError("没有图片可拼接")

    pil_imgs = [Image.open(p).convert("RGB") for p in images if p.exists()]
    if not pil_imgs:
        raise ValueError("所有图片文件都不存在")

    cell_w = max(im.width for im in pil_imgs)
    cell_h = max(im.height for im in pil_imgs)
    rows = (len(pil_imgs) + columns - 1) // columns

    grid_w = cell_w * columns + padding * (columns + 1)
    grid_h = cell_h * rows + padding * (rows + 1)
    grid = Image.new("RGB", (grid_w, grid_h), (32, 32, 32))
    draw = ImageDraw.Draw(grid)

    try:
        font = ImageFont.truetype("msyh.ttc", 32)
    except OSError:
        font = ImageFont.load_default()

    for idx, im in enumerate(pil_imgs):
        r, c = divmod(idx, columns)
        x = padding + c * (cell_w + padding)
        y = padding + r * (cell_h + padding)
        if im.size != (cell_w, cell_h):
            im = im.resize((cell_w, cell_h))
        grid.paste(im, (x, y))
        draw.text((x + 12, y + 8), str(idx + 1), fill=(255, 220, 80), font=font)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    grid.save(out_path, quality=90)
    return out_path
