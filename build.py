"""一键打包脚本

用法：
    python build.py            # onedir 模式（推荐：启动快，产物是文件夹）
    python build.py --onefile  # onefile 模式（一个 exe，启动慢）
    python build.py --clean    # 先清理 build/ dist/ 再打包

打包前会自动检查并安装 PyInstaller。
"""
from __future__ import annotations
import argparse
import io
import shutil
import subprocess
import sys
from pathlib import Path

# 把 stdout/stderr 包成 UTF-8，让 emoji 在 GBK 控制台不报错
if hasattr(sys.stdout, "buffer"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "buffer"):
    sys.stderr = io.TextIOWrapper(sys.stderr.buffer, encoding="utf-8", errors="replace")


HERE = Path(__file__).resolve().parent


def ensure_dependencies() -> None:
    req = HERE / "requirements.txt"
    if req.exists():
        print("[build] 安装/检查项目依赖（requirements.txt）…")
        subprocess.check_call(
            [sys.executable, "-m", "pip", "install", "-q", "-r", str(req)]
        )
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        print("[build] 未检测到 PyInstaller，正在安装…")
        subprocess.check_call(
            [sys.executable, "-m", "pip", "install", "-q", "pyinstaller>=6.0"]
        )


def clean() -> None:
    for name in ("build", "dist", "__pycache__"):
        target = HERE / name
        if target.exists():
            print(f"[build] 清理 {target}")
            shutil.rmtree(target, ignore_errors=True)


def run_pyinstaller(spec: str) -> int:
    cmd = [sys.executable, "-m", "PyInstaller", spec, "--noconfirm"]
    print(f"[build] 执行: {' '.join(cmd)}")
    return subprocess.call(cmd, cwd=HERE)


def main() -> int:
    parser = argparse.ArgumentParser(description="医学分镜头生成器 打包脚本")
    parser.add_argument("--onefile", action="store_true",
                        help="使用 onefile 模式（一个 exe）")
    parser.add_argument("--clean", action="store_true",
                        help="打包前清理 build/dist 目录")
    args = parser.parse_args()

    ensure_dependencies()

    if args.clean:
        clean()

    spec = "medical_storyboard_onefile.spec" if args.onefile else "medical_storyboard.spec"
    rc = run_pyinstaller(spec)

    if rc == 0:
        if args.onefile:
            exe = HERE / "dist" / "医学分镜头生成器.exe"
            print()
            print(f"✅ 打包完成 → {exe}")
            print(f"    大小约 {exe.stat().st_size / 1024 / 1024:.1f} MB")
            print(f"    双击即可启动；首次启动会在同目录创建 data/ 存数据")
        else:
            out_dir = HERE / "dist" / "医学分镜头生成器"
            exe = out_dir / "医学分镜头生成器.exe"
            print()
            print(f"✅ 打包完成 → {out_dir}")
            print(f"    入口 exe: {exe}")
            print(f"    整个文件夹拷给用户即可，双击 .exe 启动")
            print(f"    首次启动会在 .exe 同目录创建 data/ 存配置和产物")
    else:
        print()
        print(f"❌ 打包失败，退出码 {rc}")
    return rc


if __name__ == "__main__":
    sys.exit(main())
