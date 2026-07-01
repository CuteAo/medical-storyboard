# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for 医学分镜头生成器（原生 GUI 版本，PySide6）

打包命令:
    pyinstaller medical_storyboard.spec --noconfirm
或:
    python build.py
"""
from PyInstaller.utils.hooks import collect_all, copy_metadata

block_cipher = None

datas = []
binaries = []
hiddenimports = []

# 1. 收集 PySide6 完整资源
for pkg in ("PySide6",):
    try:
        d, b, h = collect_all(pkg)
        datas += d
        binaries += b
        hiddenimports += h
    except Exception as e:
        print(f"[spec] collect_all({pkg}) skipped: {e}")

# 2. metadata
for pkg in (
    "PySide6", "openai", "anthropic", "python-docx",
    "pandas", "Pillow", "tenacity", "openpyxl", "PyYAML", "requests",
):
    try:
        datas += copy_metadata(pkg)
    except Exception as e:
        print(f"[spec] copy_metadata({pkg}) skipped: {e}")

# 3. 项目自身资源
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

# 排除不需要的大模块（避免和已选 Qt 绑定冲突；剔除大体积可选包）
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

# ---------- PySide6 二级瘦身：剔除我们不用的 Qt 组件 ----------
_PYSIDE_BLOCK = [
    "Qt6WebEngine", "QtWebEngine", "qtwebengine_locales", "qtwebengine_resources",
    "Qt6Multimedia", "QtMultimedia",
    "Qt6Quick", "QtQuick",
    "Qt6Qml", "QtQml",
    "Qt63D", "Qt3D",
    "Qt6Pdf", "QtPdf",
    "Qt6Charts", "QtCharts",
    "Qt6DataVisualization", "QtDataVisualization",
    "Qt6Designer", "QtDesigner",
    "Qt6Help", "QtHelp",
    "Qt6ShaderTools",
    "Qt6Test", "QtTest",
    "Qt6Sql", "QtSql",
    "Qt6Bluetooth", "QtBluetooth",
    "Qt6Nfc", "QtNfc",
    "Qt6Positioning", "QtPositioning",
    "Qt6Location", "QtLocation",
    "Qt6Sensors", "QtSensors",
    "Qt6RemoteObjects", "QtRemoteObjects",
    "Qt6SerialBus", "QtSerialBus",
    "Qt6SerialPort", "QtSerialPort",
    "Qt6SpatialAudio", "QtSpatialAudio",
    "Qt6TextToSpeech", "QtTextToSpeech",
    "Qt6Scxml", "QtScxml",
    "Qt6StateMachine", "QtStateMachine",
    "Qt6NetworkAuth", "QtNetworkAuth",
    "Qt6OpenGL", "QtOpenGL",
    "Qt6HttpServer", "QtHttpServer",
    "Qt6UiTools", "QtUiTools",
    "opengl32sw",
    "avcodec", "avformat", "avutil", "swscale", "swresample", "ffmpeg",
    "PySide6/qml/",
    "PySide6/translations/qt",
    "PySide6/translations/assistant",
    "PySide6/translations/designer",
    "PySide6/translations/linguist",
    "PySide6/translations/qtwebengine",
    "PySide6/resources/qtwebengine",
    "PySide6/metatypes/",
    "PySide6/3rd_party",
    "PySide6/include/",
    "PySide6/doc/",
    "PySide6/glue/",
    "PySide6/typesystems/",
    "PySide6/scripts/",
]


def _keep(item):
    name = str(item[0]).replace("\\", "/").lower()
    for pat in _PYSIDE_BLOCK:
        if pat.lower() in name:
            return False
    return True


a.binaries = [b for b in a.binaries if _keep(b)]
a.datas = [d for d in a.datas if _keep(d)]

pyz = PYZ(a.pure, a.zipped_data, cipher=block_cipher)

# onedir 模式：启动快，产物是文件夹
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="医学分镜头生成器",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,           # 原生 GUI：不要黑框
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.zipfiles,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="医学分镜头生成器",
)
