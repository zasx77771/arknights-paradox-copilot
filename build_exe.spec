# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包脚本（onedir）。

产物：dist/arknights-paradox-copilot/arknights-paradox-copilot.exe
用法：python -m PyInstaller build_exe.spec --noconfirm --clean
"""
from PyInstaller.utils.hooks import collect_all

datas = []
binaries = []
hiddenimports = []

# 第三方：把包数据/二进制/子模块彻底收进来（rapidocr 的 onnx 模型与 config.yaml、
# onnxruntime 的 DLL、cv2 的二进制都在这里）
for pkg in ("rapidocr_onnxruntime", "onnxruntime", "cv2", "asst"):
    d, b, h = collect_all(pkg)
    datas += d
    binaries += b
    hiddenimports += h

# arktools 走 stream_run.py 里的显式 import，由静态分析 + pathex 收集；
# 这里补齐关键子模块，避免动态导入遗漏。
hiddenimports += [
    "arktools.paths",
    "arktools._version",
    "arktools.config",
    "arktools.paradox.adb",
    "arktools.paradox.geometry",
    "arktools.paradox.ocrgrid",
    "arktools.paradox.nav",
    "arktools.prts.http",
    "arktools.prts.level_catalog",
    "arktools.prts.copilot_repo",
    "arktools.maa.runner",
    "asst.asst",
]

a = Analysis(
    ["scripts/stream_run.py"],
    pathex=["."],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    runtime_hooks=[],
    # story 模块与悖论工具无关，不打包；顺带排掉常见大依赖
    excludes=["arktools.story", "matplotlib", "scipy", "pandas", "pytest", "IPython"],
    noarchive=False,
)
pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="arknights-paradox-copilot",
    console=True,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    name="arknights-paradox-copilot",
)
