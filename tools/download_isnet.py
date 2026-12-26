"""Optional manual install. Never replace an existing, different model."""

import hashlib
import os
from pathlib import Path
import tempfile
import urllib.request


def install():
    folder = Path(os.environ.get("U2NET_HOME") or Path.home() / ".u2net")
    folder.mkdir(exist_ok=True, parents=True)
    path = folder / "isnet-general-use.onnx"
    if path.exists():
        raise FileExistsError(f"Đã có tệp {path}. Kiểm tra trước khi tải lại.")
    digest = hashlib.sha256()
    with tempfile.NamedTemporaryFile(dir=folder, delete=False) as stream:
        tmp = Path(stream.name)
    try:
        with (
            urllib.request.urlopen(
                "https://github.com/danielgatis/rembg/releases/download/v0.0.0/isnet-general-use.onnx",
                timeout=60,
            ) as src,
            tmp.open("wb") as out,
        ):
            while chunk := src.read(262144):
                digest.update(chunk)
                out.write(chunk)
                if out.tell() > 200 * 1024**2:
                    raise ValueError("Tệp quá lớn")
        if digest.hexdigest() != "60920e99c45464f2ba57bee2ad08c919a52bbf852739e96947fbb4358c0d964a":
            raise ValueError("IS-Net không khớp SHA256")
        if os.name == "nt":
            os.rename(tmp, path)
        else:
            os.link(tmp, path)
        print(path)
    finally:
        tmp.unlink(missing_ok=True)


if __name__ == "__main__":
    install()
