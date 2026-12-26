# -*- mode: python ; coding: utf-8 -*-
import os
from importlib.util import find_spec
from pathlib import Path
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

root = Path(SPECPATH).parent
onefile = os.environ.get("PM_LAYOUT") == "onefile"
assets = [(str(root / "Icon" / "*.svg"), "Icon")]
assets.append((str(root / "Presets" / "*.json"), "Presets"))
for filename in ("manifest.json", "index.html", "bridge_panel.js", "file_access.js", "portrait_pipeline.js"):
    assets.append((str(root / "PhotoMasterBridge" / filename), "PhotoMasterBridge"))
assets += collect_data_files("mediapipe")
a = Analysis(
    [str(root / "main.py")],
    pathex=[str(root)],
    binaries=collect_dynamic_libs("mediapipe") + (collect_dynamic_libs("onnxruntime") if find_spec("onnxruntime") else []),
    datas=assets,
    hiddenimports=["PySide6.QtSvg","win32timezone","PIL.ImageCms","shiboken6"],
    excludes=["torch", "tensorflow", "rembg"],
    noarchive=False,
)
pyz = PYZ(a.pure)
options = dict(name="PhotoMaster", console=False, debug=False, strip=False, upx=False)
if onefile:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], **options)
else:
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, **options)
    bundle = COLLECT(exe, a.binaries, a.datas, name="PhotoMaster", strip=False, upx=False)
