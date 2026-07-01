# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec - 原生 GUI onefile 单 exe 模式

产物为单一 .exe（约 80-150 MB），双击启动；启动稍慢（解压临时目录 5-10 秒）。

打包命令:
    pyinstaller medical_storyboard_onefile.spec --noconfirm
或:
    python build.py --onefile
"""
from PyInstaller.utils.hooks import collect_all, copy_metadata

block_cipher = None

datas = []
binaries = []
hiddenimports = []

for pkg in ("PySide6",):
    try:
        d, b, h = collect_all(pkg)
        datas += d
        binaries += b
        hiddenimports += h
    except Exception as e:
        print(f"[spec] collect_all({pkg}) skipped: {e}")

for pkg in (
    "PySide6", "openai", "anthropic", "python-docx",
    "pandas", "Pillow", "tenacity", "openpyxl", "PyYAML", "requests",
):
    try:
        datas += copy_metadata(pkg)
    except Exception as e:
        print(f"[spec] copy_metadata({pkg}) skipped: {e}")

datas += [
    ("gui", "gui"),
    ("src", "src"),
    ("prompts", "prompts"),
    ("config.example.yaml", "."),
    ("使用指南.md", "."),
    ("README.md", "."),
]

hiddenimports += [
    "PySide6.QtCore", "PySide6.QtGui", "PySide6.QtWidgets",
    "openai", "anthropic", "docx",
    "PIL", "PIL.Image", "PIL.ImageDraw", "PIL.ImageFont",
    "yaml", "pandas", "openpyxl", "tenacity", "requests",
    "src", "src.config", "src.config_io", "src.llm",
    "src.image_gen", "src.vision", "src.docx_io",
    "src.library", "src.prompts_io", "src.pipeline",
    "src.steps", "src.steps.step1_refine", "src.steps.step2_plan",
    "src.steps.step3_storyboard", "src.steps.step4_image", "src.steps.step5_review",
    "gui", "gui.app", "gui.main_window", "gui.workers", "gui.common",
    "gui.tab_workbench", "gui.tab_config", "gui.tab_prompts",
    "gui.tab_library", "gui.tab_browse",
]

excludes = [
    "streamlit", "altair", "pyarrow", "tornado", "watchdog",
    "PyQt5", "PyQt6", "PyQt6-Qt6", "PyQt6-sip", "PyQt5-Qt5", "PyQt5-sip",
    "shiboken2", "PySide2",
    "torch", "torchvision", "torchaudio",
    "tensorflow", "keras",
    "scipy", "numba", "llvmlite",
    "matplotlib",
    "IPython", "ipykernel", "ipywidgets",
    "jupyter", "notebook", "jupyterlab",
    "tkinter",
]

a = Analysis(
    ["launcher.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    excludes=excludes,
    cipher=block_cipher,
    noarchive=False,
)

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.zipfiles,
    a.datas,
    [],
    name="医学分镜头生成器",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=None,
)
