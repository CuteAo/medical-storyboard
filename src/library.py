from __future__ import annotations
from pathlib import Path
from datetime import datetime

from .config import PROJECT_ROOT
from .docx_io import read_docx_text


LIBRARY_DIR = PROJECT_ROOT / "library"
SUPPORTED_EXTS = {".docx", ".txt", ".md"}


def ensure_dir() -> Path:
    LIBRARY_DIR.mkdir(parents=True, exist_ok=True)
    return LIBRARY_DIR


def list_library() -> list[dict]:
    ensure_dir()
    out = []
    for p in sorted(LIBRARY_DIR.iterdir()):
        if not p.is_file() or p.suffix.lower() not in SUPPORTED_EXTS:
            continue
        out.append({
            "name": p.name,
            "size": p.stat().st_size,
            "ext": p.suffix.lower(),
            "modified": datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d %H:%M"),
        })
    return out


def add_file(filename: str, content: bytes, overwrite: bool = True) -> Path:
    ensure_dir()
    target = LIBRARY_DIR / filename
    if target.exists() and not overwrite:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        target = target.with_stem(f"{target.stem}_{ts}")
    target.write_bytes(content)
    return target


def add_text(name: str, text: str, ext: str = ".txt") -> Path:
    ensure_dir()
    safe_name = name.strip() or "untitled"
    if not safe_name.endswith(tuple(SUPPORTED_EXTS)):
        safe_name += ext
    target = LIBRARY_DIR / safe_name
    target.write_text(text, encoding="utf-8")
    return target


def update_text(name: str, text: str) -> Path:
    target = LIBRARY_DIR / name
    if target.suffix.lower() == ".docx":
        raise ValueError("docx 文件请通过删除+重新上传的方式更新；UI 中只允许编辑 txt/md")
    target.write_text(text, encoding="utf-8")
    return target


def remove_file(name: str) -> bool:
    target = LIBRARY_DIR / name
    if target.exists():
        target.unlink()
        return True
    return False


def read_one(name: str) -> str:
    p = LIBRARY_DIR / name
    if not p.exists():
        raise FileNotFoundError(p)
    if p.suffix.lower() == ".docx":
        return read_docx_text(p)
    return p.read_text(encoding="utf-8")


def read_combined(names: list[str], with_headers: bool = True) -> str:
    parts: list[str] = []
    for n in names:
        try:
            text = read_one(n)
        except FileNotFoundError:
            continue
        if with_headers:
            parts.append(f"\n\n========== 资料: {n} ==========\n\n")
        parts.append(text)
    return "".join(parts).strip()
