"""Windows release driver. No arguments means a read-only preflight."""

import argparse
import ast
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import sysconfig
import venv

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
ENV = ROOT / ".build-venv"
PY = ENV / "Scripts" / "python.exe"
OUT = ROOT / "dist"


def preflight():
    version = ast.literal_eval(
        ast.parse((ROOT / "photomaster" / "__init__.py").read_text(encoding="utf-8")).body[0].value
    )
    bridge = ROOT / "PhotoMasterBridge"
    manifest = json.loads((bridge / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["id"] == "com.photomaster.uxp.bridge" and manifest["version"] == version
    assert {".pyw", ".exe"} <= set(manifest["requiredPermissions"]["launchProcess"]["extensions"])
    for name in (
        "tools/launch_app.py",
        "tools/Start_Photoshop.cmd",
        "tools/Start_Standalone.cmd",
        "PhotoMaster_Standalone.pyw",
        "PhotoMaster_Photoshop.pyw",
        "Presets/Chan_dung_nhe.json",
        "Presets/PortraitRules.json",
        "Icon/app.svg",
        "Icon/check.svg",
        "Icon/up.svg",
        "Icon/down.svg",
        "requirements.txt",
        "build/PhotoMaster.iss",
        "PhotoMasterBridge/index.html",
        "PhotoMasterBridge/bridge_panel.js",
        "PhotoMasterBridge/file_access.js",
        "PhotoMasterBridge/portrait_pipeline.js",
    ):
        if not (ROOT / name).stat().st_size:
            raise ValueError(name)
    for directory in (ROOT, ROOT / "tools", ROOT / "photomaster", BUILD):
        for file in directory.glob("*.py*") if directory == ROOT else directory.rglob("*.py*"):
            if file.suffix in (".py", ".pyw"):
                compile(file.read_bytes(), str(file), "exec")
    compile((BUILD / "PhotoMaster.spec").read_bytes(), "PhotoMaster.spec", "exec")
    print(f"Source and resources OK: {version}")
    return version


def compiler():
    configured = os.environ.get("ISCC") or shutil.which("ISCC.exe")
    if configured and Path(configured).is_file():
        return Path(configured).resolve()
    for key in ("ProgramFiles(x86)", "ProgramFiles", "LOCALAPPDATA"):
        if os.environ.get(key):
            base = Path(os.environ[key])
            for folder in (base, base / "Programs"):
                exe = folder / "Inno Setup 6" / "ISCC.exe"
                if exe.is_file():
                    return exe
    raise RuntimeError("Install Inno Setup 6.3+ or set ISCC to its ISCC.exe.")


def run(*args, env=None):
    subprocess.run(list(map(str, args)), cwd=ROOT, env=env, check=True)


def release(mode):
    version = preflight()
    if mode == "check":
        return
    if sysconfig.get_platform() != "win-amd64" or not (3, 10) <= sys.version_info[:2] <= (3, 12):
        raise RuntimeError("Requires Windows x64 and Python 3.10-3.12 with Tcl/Tk")
    iscc = compiler() if mode == "installer" else None
    if ENV.exists() and not (ENV / "pyvenv.cfg").is_file():
        raise RuntimeError("Expected a private build environment in .build-venv")
    if not PY.exists():
        venv.EnvBuilder(with_pip=True).create(ENV)
    run(
        PY,
        "-I",
        "-c",
        "import sys,sysconfig,tkinter; assert sys.prefix!=sys.base_prefix and sysconfig.get_platform()=='win-amd64' and (3,10)<=sys.version_info[:2]<=(3,12)",
    )
    run(
        PY,
        "-I",
        "-m",
        "pip",
        "install",
        "--only-binary=:all:",
        "-r",
        ROOT / "requirements.txt",
        "pyinstaller>=6.12,<7",
    )
    run(PY, "-I", "-m", "pip", "check")
    run(PY, ROOT / "main.py", "--self-test")
    layout = "onefile" if mode == "onefile" else "onedir"
    target = OUT / layout
    run(
        PY,
        "-I",
        "-m",
        "PyInstaller",
        "--clean",
        "--noconfirm",
        "--distpath",
        target,
        "--workpath",
        ROOT / ".build-cache" / layout,
        BUILD / "PhotoMaster.spec",
        env=dict(os.environ, PM_LAYOUT=layout),
    )
    exe = (target if layout == "onefile" else target / "PhotoMaster") / "PhotoMaster.exe"
    run(exe, "--self-test")
    if iscc:
        run(
            iscc,
            f"/DPMVersion={version}",
            f"/DPMSource={exe.parent}",
            f"/O{OUT}",
            BUILD / "PhotoMaster.iss",
        )
        exe = OUT / "PhotoMaster_Setup.exe"
    if not exe.is_file():
        raise FileNotFoundError(exe)
    print("Ready:", exe)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "mode", nargs="?", default="check", choices=("check", "onedir", "onefile", "installer")
    )
    release(parser.parse_args().mode)
