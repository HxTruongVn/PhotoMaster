"""Find existing Bridge copies in known Adobe locations without scanning whole drives."""

from pathlib import Path
import os
from . import bridge_install as bridge, installation as cfg


def roots():
    bases = []
    selected = cfg.chosen_photoshop()
    if selected:
        bases.append(Path(selected).parent)
    if os.name == "nt":
        from photomaster.photoshop.windows_host import _find_photoshop_exe

        found = _find_photoshop_exe()
        if found:
            bases.append(Path(found).parent)
    for key in ("ProgramFiles", "ProgramW6432"):
        if os.getenv(key):
            bases.extend(sorted((Path(os.environ[key]) / "Adobe").glob("*Photoshop*"), reverse=True))
    candidates = []
    for base in dict.fromkeys(bases):
        candidates.extend(
            base / p
            for p in (
                "Plug-ins",
                "Plugins",
                "Plug-ins/UXP",
                "Required/UXP",
                "Required/Plug-ins",
                "Required/UXP/Plugins",
                "UXP/Plugins",
            )
        )
    for key in ("APPDATA", "LOCALAPPDATA", "CommonProgramFiles", "ProgramData"):
        if os.getenv(key):
            parent = Path(os.environ[key]) / "Adobe" / "UXP" / "Plugins"
            candidates.extend([parent / "External", parent / "Internal", parent])
    return list(dict.fromkeys(p.resolve() for p in candidates if p.is_dir()))


def detect(parents=None):
    targets = []
    old = bridge.saved()
    if (
        old
        and old.parent.is_dir()
        and old != bridge.SOURCE.resolve()
        and (bridge.owns(old) or old.name.casefold() == "photomasterbridge")
    ):
        targets.append(old)
    for parent in roots() if parents is None else parents:
        try:
            for d in parent.iterdir():
                if d.name.startswith((".", "PhotoMasterBridge-backup-", "Bridge-removed-")):
                    continue
                if (
                    d.is_dir()
                    and not d.is_symlink()
                    and d.resolve() == d
                    and d != bridge.SOURCE.resolve()
                    and bridge.owns(d)
                ):
                    targets.append(d)
        except OSError:
            continue
    return list(dict.fromkeys(targets))
