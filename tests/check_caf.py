"""Run directly with python tests/check_preferences.py. No desktop or Photoshop needed."""

import sys, os, types, tempfile
from pathlib import Path
from unittest.mock import patch

os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.modules["mediapipe"] = types.SimpleNamespace()
for name in ("winreg", "win32api", "win32gui", "win32con", "win32event", "winerror"):
    sys.modules[name] = types.SimpleNamespace()
from PySide6.QtWidgets import QApplication
from photomaster.standalone.window import StandaloneWindow
from photomaster.photoshop.window import PhotoshopWindow, PhotoshopBridge

app = QApplication([])
app.setQuitOnLastWindowClosed(False)
for method in ("_start_ps_auto_launcher", "_start_ps_lifecycle_watcher", "_start_ps_f2_listener"):
    setattr(PhotoshopWindow, method, lambda self: None)
PhotoshopBridge.start_server = lambda **kwargs: None


def opened(cls=StandaloneWindow):
    window = cls()
    window.show()
    app.processEvents()
    return window


with (
    tempfile.TemporaryDirectory() as tmp,
    patch(
        "photomaster.ui.preferences.location",
        side_effect=lambda local: Path(tmp) / ("standalone.json" if local else "photoshop.json"),
    ),
):
    from PIL import Image
    import numpy as np

    for cls in [StandaloneWindow, PhotoshopWindow]:
        w = opened(cls)
        assert (w.caf_engine.findData("photoshop") >= 0) == (not w.local)
        w.caf_enabled.setChecked(True)
        w.caf_engine.setCurrentIndex(w.caf_engine.findData("telea"))
        w.caf_overlap.setValue(2.5)
        w.caf_feather.setValue(1.5)
        w.caf_overlap.setValue(1)
        assert w.caf_options["feather"] == 1
        w.caf_feather.setValue(0)
        assert w._read_controls()["caf_options"] == dict(engine="telea", overlap=1, feather=0)
        w.chk_cut.setChecked(True)
        assert w.chk_cut.isChecked() and w._read_controls()["caf"]
        w.close()
        w = opened(cls)
        assert w.caf_enabled.isChecked() and w.caf_options["engine"] == "telea"
        w.chk_cut.setChecked(True)
        assert w.caf_enabled.isChecked()
        w.session.landmarks = dict(face_count=1, lx=30, rx=70, ly=50, ry=50, top_y=5, chin_y=88)
        p = dict(
            spec=dict(w=100, h=100),
            final_dist_pc=0.4,
            final_eye_y_pc=0.5,
            final_dx_norm=0.1,
            final_rot_deg=0,
        )
        source = Image.new("RGB", (100, 100), "red")
        alpha = Image.new("L", source.size)
        alpha.paste(255, (0, 50, 100, 100))
        crop = Image.new("RGB", source.size, "white")
        crop.paste(source, (10, 0))
        if w.local:
            w.renderer.draft_mask = (
                w.session.local_identity,
                None,
                None,
                w.cut_engine.currentData(),
                w.repair.isChecked(),
                alpha,
            )
            out = w._local_draft(source, crop, p)
        else:
            w.session.document_id = 33
            w.session.document_state = 2
            mat = np.asarray(alpha)
            w.session.mask_edit = ((33, 2), mat)
            token = (
                w._quick_source,
                33,
                w.ps_options["refine"].isChecked() and w.ps_options["srgb"].isChecked(),
                "Vùng đã sửa",
                id(mat),
                False,
            )
            w._quick_ready = (token, alpha, mat, "", None)
            out = w._quick_composite(source, crop, p)
        assert out.getpixel((0, 60)) == (255, 189, 147)
        assert out.getpixel((0, 20)) != (255, 0, 0)
        assert w.ps_render.text() == "Dựng thử"
        if w.local:
            import time
            from PySide6.QtTest import QTest
            from PySide6.QtGui import QKeySequence

            def wait():
                end = time.monotonic() + 8
                while w._running and time.monotonic() < end:
                    app.processEvents()
                    time.sleep(.01)
                assert not w._running, w.status.text()

            w.chk_cut.setChecked(False)
            w.combo.setCurrentText("13x18")
            w.sld_dist.setValue(15)
            w.sld_move_x.setValue(15)
            file = Path(tmp) / "portrait.png"
            source.save(file)
            w.session.local_identity = w.session.sources.local(file).identity
            w.session.paths = [str(file)]
            w.session.preview = np.asarray(source)
            w.session.landmarks.update(chin_y=80)
            with patch("photomaster.caf.core.fill", side_effect=lambda im,*a: im) as fill:
                w.activateWindow()
                app.processEvents()
                QTest.keySequence(w, QKeySequence("Ctrl+P"))
                wait()
                assert w.renderer.proof is not None, w.status.text()
                assert w.renderer.proof[2].size == (1500, 2126)
                assert w.canvas.current.height() == 1800
                assert fill.call_count == 1
                w.chk_reopen.setChecked(False)
                w.preferences.set_folder(tmp)
                w._on_f2_pressed()
                wait()
                assert fill.call_count == 1, w.status.text()
                output = next(Path(tmp).rglob("*.jpg"))
                with Image.open(output) as image:
                    assert image.size == (1500, 2126)
                w.sld_move_x.setValue(12)
                w._on_f2_pressed()
                wait()
                assert fill.call_count == 2
        w.close()
    print("PASS inline CAF, engines, F2, preview, overlap and profile")
