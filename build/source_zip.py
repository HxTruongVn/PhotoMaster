"""Create an updatable source archive from an explicitly reviewed file list."""

from pathlib import Path
import sys
import json

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools import maintenance as m
from photomaster import __version__


def bundle(root=ROOT):
    names = (root / "build/source_files.txt").read_text(encoding="utf-8").splitlines()
    files = {}
    for name in names:
        if not m.allowed(name) or name in files:
            raise ValueError(name)
        data = m.safe(root, name).read_bytes()
        if name.endswith((".cmd", ".iss")):
            data = data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n")
        files[name] = data
    files[m.INDEX] = json.dumps(
        dict(
            id="photomaster-source",
            version=__version__,
            files={k: m.digest(v) for k, v in files.items()},
        ),
        indent=2,
    ).encode()
    m.check(files)
    return files


if __name__ == "__main__":
    dest = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "dist"
    dest.mkdir(parents=True, exist_ok=True)
    archive = dest / f"PhotoMaster_{__version__}_Source.zip"
    files = bundle()
    m.write(archive, m.pack(files))
    if m.read_zip(archive) != files:
        raise RuntimeError("Invalid ZIP")
    print(archive, len(files))
