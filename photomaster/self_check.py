"""Check the actual runtime, assets and offline models without opening Photoshop."""


def check():
    from PySide6.QtWidgets import QApplication
    from PySide6.QtGui import QIcon
    from .paths import RESOURCES
    from .core import face_analysis
    from .standalone.window import StandaloneWindow
    from .photoshop.window import PhotoshopWindow
    from tools import bridge_install, setup_window
    import numpy as np

    app = QApplication.instance() or QApplication([])
    if not app or not all((StandaloneWindow, PhotoshopWindow, setup_window.Wizard)):
        raise RuntimeError("Không nạp được giao diện")
    if not bridge_install.valid(bridge_install.SOURCE):
        raise RuntimeError("Thiếu PhotoMaster Bridge")
    if QIcon(str(RESOURCES / "Icon" / "app.svg")).pixmap(32, 32).isNull():
        raise RuntimeError("Không đọc được SVG")
    frame = np.zeros((128, 128, 3), dtype=np.uint8)
    try:
        face_analysis._get_face_mesh().process(frame)
        face_analysis._get_segmenter().process(frame)
    finally:
        face_analysis._close_mediapipe_models()
    print("Photo Master self-test OK")
    return 0
