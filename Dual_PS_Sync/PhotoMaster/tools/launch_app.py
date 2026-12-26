"""Route file associations (including the UXP launch) through the same environment."""

import os
import subprocess
import sys
from pathlib import Path


def start(local):
    root = Path(__file__).resolve().parents[1]
    env = root / ".venv"
    ready = Path(sys.prefix) == env and os.environ.pop("PM_ENV_READY", "") == str(env)
    if os.name == "nt" and not ready:
        # A healthy UXP launch should not flash a console or invoke a shell.
        python = env / "Scripts" / "python.exe"
        if python.exists():
            try:
                result = subprocess.run(
                    [
                        str(python),
                        "-I",
                        str(root / "tools" / "setup_environment.py"),
                        "Standalone" if local else "Photoshop",
                        "--ready-only",
                    ],
                    cwd=str(root),
                    creationflags=subprocess.CREATE_NO_WINDOW,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    env=dict(os.environ, PYTHONHOME="", PYTHONPATH="", PYTHONNOUSERSITE="1"),
                )
                if result.returncode == 0:
                    return 0
            except OSError:
                pass
        script = "Start_Standalone.cmd" if local else "Start_Photoshop.cmd"
        subprocess.Popen(
            [os.environ["COMSPEC"], "/d", "/c", "tools\\" + script],
            cwd=str(root),
            creationflags=subprocess.CREATE_NEW_CONSOLE,
        )
        return 0
    from main import main

    return main(["--standalone" if local else "--photoshop"])
