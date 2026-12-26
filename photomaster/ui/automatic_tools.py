"""One preview transaction for a portrait or a folder."""

from dataclasses import asdict, replace
import json, os, threading
from pathlib import Path
from PIL import Image
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QPixmap, QImage
from PySide6.QtWidgets import (
    QDialog,
    QCheckBox,
    QHBoxLayout,
    QVBoxLayout,
    QLabel,
    QComboBox,
    QSpinBox,
    QSlider,
    QPushButton,
    QFileDialog,
    QProgressDialog,
    QMessageBox,
    QSizePolicy,
)
from photomaster.core.portrait_tools import Recipe, LIMITS, build, load_garment, resolve, plan_edits
from photomaster.core.portrait_rules import load_rules
from photomaster.core.body_regions import analyze


def work(owner, label, fn, cancellable=True):
    results = []

    def run():
        try:
            results.append(fn())
        except Exception as exc:
            results.append(exc)

    progress = QProgressDialog(label, "Hủy", 0, 0, owner)
    if not cancellable:
        progress.setCancelButton(None)
        progress.setWindowFlag(Qt.WindowCloseButtonHint, False)
    progress.setWindowTitle("Tinh chỉnh")
    timer = QTimer(progress)
    timer.timeout.connect(lambda: progress.accept() if results else None)
    timer.start(50)
    threading.Thread(target=run, daemon=True).start()
    progress.exec()
    while not cancellable and not results:
        progress.exec()
    timer.stop()
    cancelled = progress.wasCanceled()
    progress.deleteLater()
    if (cancelled and cancellable) or not results:
        raise InterruptedError()
    if isinstance(results[0], Exception):
        raise results[0]
    return results[0]


def preset(file, recipe=None):
    path = Path(file)
    if recipe is not None:
        values = asdict(recipe)
        if recipe.garment:
            try:
                values["garment"] = os.path.relpath(recipe.garment, path.parent)
            except ValueError:
                pass
        path.write_text(json.dumps(values, ensure_ascii=False, indent=2), encoding="utf-8")
        return
    values = json.loads(path.read_text(encoding="utf-8-sig"))
    result = Recipe(**values)
    if result.garment:
        values["garment"] = str((path.parent / result.garment).resolve())
        load_garment(values["garment"])
    return Recipe(**values)


class ToolsDialog(QDialog):
    def __init__(self, parent, recipe, sample, lm, regions, batch, guard=None):
        super().__init__(parent)
        self.setWindowTitle("Photo Master   ·   Tinh chỉnh")
        self.resize(920, 680)
        self.sample, self.lm, self.regions, self.batch, self.guard = (
            sample,
            lm,
            regions,
            batch,
            guard,
        )
        self.template = None
        self.loaded = ""
        self.setStyleSheet(
            "QDialog{background:#eef3f8} QLabel{color:#253954} QSpinBox,QComboBox,QPushButton{color:#243b54;background:white;border:1px solid #bfcede;padding:5px;border-radius:5px} QPushButton#ok{background:#0968bc;color:white} QPushButton:hover{border-color:#1474c2}"
        )
        root = QHBoxLayout(self)
        self.view = QLabel("Chưa có ảnh mẫu. Thông số sẽ áp dụng cho từng ảnh trong thư mục.")
        self.view.setWordWrap(True)
        self.view.setMinimumSize(300, 250)
        self.view.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)
        self.view.setStyleSheet("background:#202936;color:white;padding:6px")
        self.view.setAlignment(Qt.AlignCenter)
        root.addWidget(self.view, 1)
        side = QVBoxLayout()
        root.addLayout(side)

        def row():
            bar = QHBoxLayout()
            side.addLayout(bar)
            return bar

        def button(bar, text, fn):
            b = QPushButton(text)
            b.setAutoDefault(False)
            b.clicked.connect(lambda _: fn())
            bar.addWidget(b)
            return b

        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.render)
        self.fields = {}
        self.auto_fields = {}
        self.sliders = {}
        self.syncing = False
        self.rules = load_rules()
        self.suggestions = {}

        def field(name, title):
            bar = row()
            bar.addWidget(QLabel(title), 1)
            spin = QSpinBox()
            spin.setRange(*LIMITS[name])
            spin.setSuffix("%")
            spin.setMinimumWidth(92)
            slider = QSlider(Qt.Horizontal)
            slider.setRange(*LIMITS[name])
            slider.setAccessibleName(title)
            slider.setMinimumWidth(90)
            self.sliders[name] = slider
            slider.valueChanged.connect(spin.setValue)
            spin.valueChanged.connect(slider.setValue)
            spin.valueChanged.connect(lambda n: self.manual(name))
            bar.addWidget(slider, 2)
            self.fields[name] = spin
            if name in ("balance", "light", "saturation", "hair"):
                auto = QCheckBox("Auto")
                auto.toggled.connect(lambda on: self.suggest(name, on))
                self.auto_fields[name] = auto
                bar.addWidget(auto)
            bar.addWidget(spin)

        side.addWidget(QLabel("<b>01   Cân vai</b>"))
        field("balance", "Cân đường vai")
        field("trim", "Nâng thêm · trái − / phải +")
        self.fields["trim"].setToolTip(
            "Theo bên nhìn trên ảnh. Giá trị dương nâng bên phải và hạ bên trái."
        )
        field("width", "Độ rộng vai")
        side.addWidget(QLabel("<b>02   Màu và ánh sáng</b>"))
        field("light", "Sáng da mặt và cổ")
        field("saturation", "Bão hòa da")
        field("hair", "Sáng tóc")
        field("shirt", "Bão hòa áo")
        side.addWidget(QLabel("<b>03   Trang phục</b>"))
        bar = row()
        self.library = QComboBox()
        self.library.setMinimumWidth(165)
        self.library.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Fixed)
        self.library.addItem("Giữ áo gốc", "")
        self.library.currentIndexChanged.connect(self.queue)
        bar.addWidget(self.library, 1)
        button(bar, "Thư mục PNG…", self.pick)
        field("scale", "Độ rộng mẫu")
        field("margin", "Nới biên áo")
        field("height", "Hạ cổ áo")
        self.note = QLabel()
        self.note.setWordWrap(True)
        self.note.setFixedWidth(405)
        side.addWidget(self.note)
        side.addStretch()
        bar = row()
        button(bar, "Mở preset", lambda: self.file(False))
        button(bar, "Lưu preset", lambda: self.file(True))
        button(bar, "Đặt lại", lambda: self.restore(Recipe()))
        bar = row()
        compare = button(bar, "Giữ xem gốc", lambda: None)
        compare.pressed.connect(lambda: self.show_image(self.sample))
        compare.released.connect(self.render)
        button(bar, "Hủy", self.reject)
        self.ok = button(bar, "Dùng cho thư mục" if batch else "Áp dụng", self.commit)
        self.ok.setObjectName("ok")
        self.restore(recipe)
        self.render()

    def queue(self, *_):
        self.timer.start(130)

    def manual(self, name):
        if self.syncing:
            return
        if name in self.auto_fields:
            self.auto_fields[name].setChecked(False)
        self.queue()

    def suggest(self, name, on):
        if self.syncing:
            return
        if on and self.sample is not None:
            try:
                if name not in self.suggestions:
                    result = resolve(Recipe(auto=(name,)), self.sample, self.regions, self.rules)
                    self.suggestions[name] = getattr(result, name)
                self.syncing = True
                self.fields[name].setValue(self.suggestions[name])
            except ValueError as e:
                self.note.setText(str(e))  # render reports missing regions, keep batch Auto
            finally:
                self.syncing = False
        self.queue()

    def restore(self, recipe):
        self.syncing = True
        for name, auto in self.auto_fields.items():
            auto.setChecked(name in recipe.auto)
        for name, spin in self.fields.items():
            spin.setValue(getattr(recipe, name))
        self.syncing = False
        for name in recipe.auto:
            self.suggest(name, True)
        if recipe.garment:
            if Path(recipe.garment).is_file():
                self.scan(Path(recipe.garment).parent, recipe.garment)
            else:
                self.library.addItem("Thiếu mẫu PNG", recipe.garment)
                self.library.setCurrentIndex(self.library.count() - 1)
        else:
            self.library.setCurrentIndex(0)
        self.queue()

    def scan(self, folder, selected=None):
        paths = sorted(
            str(f.resolve()) for f in folder.iterdir() if f.is_file() and f.suffix.lower() == ".png"
        )
        if not paths:
            raise ValueError("Thư mục chưa có mẫu PNG.")
        if selected and selected not in paths:
            raise ValueError("Không thấy mẫu đã lưu.")
        self.library.clear()
        self.library.addItem("Giữ áo gốc", "")
        for path in paths:
            self.library.addItem(Path(path).stem, path)
        self.library.setCurrentIndex(paths.index(selected) + 1 if selected else 1)

    def pick(self):
        folder = QFileDialog.getExistingDirectory(self, "Chọn thư viện mẫu áo PNG")
        if folder:
            try:
                self.scan(Path(folder))
            except Exception as exc:
                QMessageBox.warning(self, "Thư viện", str(exc))

    def recipe(self):
        return Recipe(
            auto=tuple(k for k, c in self.auto_fields.items() if c.isChecked()),
            garment=self.library.currentData() or "",
            **{k: v.value() for k, v in self.fields.items()},
        )

    def file(self, save):
        choose = QFileDialog.getSaveFileName if save else QFileDialog.getOpenFileName
        from photomaster.paths import RESOURCES

        path, _ = choose(
            self,
            "Bộ thông số",
            "" if save else str(RESOURCES / "Presets"),
            "JSON (*.json)",
        )
        if path:
            try:
                if save:
                    preset(path, self.recipe())
                else:
                    self.restore(preset(path))
            except Exception as exc:
                QMessageBox.warning(self, "Preset", str(exc))

    def show_image(self, image):
        if image is None:
            return
        buf = image.tobytes()
        q = QImage(buf, image.width, image.height, image.width * 3, QImage.Format_RGB888)
        self.view.setPixmap(
            QPixmap.fromImage(q).scaled(self.view.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        )

    def render(self):
        self.timer.stop()
        recipe = self.recipe()
        for k in ("height", "scale", "margin"):
            self.fields[k].setEnabled(bool(recipe.garment))
            self.sliders[k].setEnabled(bool(recipe.garment))
        try:
            if self.loaded != recipe.garment:
                self.template = load_garment(recipe.garment)
                self.loaded = recipe.garment
            if self.sample is not None:
                plan = plan_edits(self.sample, self.regions, self.lm, recipe, self.rules)
                stack = build(
                    self.sample,
                    (),
                    self.regions,
                    self.lm,
                    recipe,
                    self.template,
                    self.guard,
                    plan=plan,
                )
                self.show_image(stack.compose(self.sample))
            self.note.setText(
                "Mỗi ảnh tự tìm vùng. Ảnh thiếu mốc cần thiết sẽ chờ kiểm tra."
                if self.batch
                else "Xem trước trên ảnh nguồn. Vai và áo được giới hạn ngoài đầu, cổ."
            )
            if self.sample is not None and plan.reasons:
                self.note.setText(" · ".join(plan.reasons))
            if self.sample is not None and plan.motion:
                shift, method = plan.motion
                side = "phải" if shift > 0 else "trái"
                message = (
                    f"Nâng {side}, hạ bên kia ~{abs(shift):.1f} px mỗi bên."
                    if abs(shift) >= 0.05
                    else "Chưa dịch vai."
                )
                self.note.setText(f"Đo theo {method} · Ảnh mẫu\n{message}")
            return True
        except Exception as exc:
            self.show_image(self.sample)
            self.note.setText("Chưa áp dụng trên ảnh mẫu · " + str(exc))
            return self.batch and self.loaded == recipe.garment

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if hasattr(self, "timer"):
            self.queue()

    def commit(self):
        if self.render():
            self.accept()


def folder_sample(folder, local):
    import numpy as np
    from photomaster.core.image_io import batch_files, read_rgb
    from photomaster.core.face_analysis import extract_preview_landmarks
    from photomaster.core.image_source import file_identity

    for path in batch_files(folder, photoshop=not local)[:5]:
        if path.suffix.lower() in (".psd", ".psb"):
            continue
        try:
            key = file_identity(path)
            sample = read_rgb(path)
            sample.thumbnail((640, 640), Image.Resampling.LANCZOS)
            rgb = np.asarray(sample)
            lm = extract_preview_landmarks(rgb)
            if not lm or lm["face_count"] != 1:
                continue
            regions = analyze(rgb, lm)
            return key, sample, lm, regions
        except (ValueError, OSError):
            continue
    return None


def configure(w, direct=None):
    session = w.session
    batch = w.chk_batch.isChecked()
    key = session.local_identity if w.local else (session.document_id, session.document_state)
    entry = session.sources.get(key) if w.local or batch else w._full_source(key)
    if not w.local and not batch and key[0] and not entry:
        return
    sample = regions = guard = None
    lm = session.landmarks
    try:
        title = ""
        if direct is None and batch and w.batch_src_dir and Path(w.batch_src_dir).is_dir():
            folder = w.batch_src_dir
            local = w.local
            example = work(
                w,
                "Đang tìm ảnh mẫu trong thư mục…",
                lambda: folder_sample(folder, local),
            )
            if example:
                example_key, sample, lm, regions = example
                title = Path(example_key[0]).name
                if local:
                    w.folder_analysis = (example_key, regions)
        if (
            not (batch and direct is not None)
            and sample is None
            and entry
            and session.preview is not None
            and lm
            and lm.get("face_count") == 1
        ):
            title = "Ảnh đang mở"
            rgb = session.preview
            if direct is None or direct.active:
                if not session.analysis or session.analysis[0] != key:
                    session.analysis = (
                        key,
                        work(
                            w,
                            "Phân vùng một lần · Lần đầu tải khoảng 16 MB…",
                            lambda: analyze(rgb, lm),
                        ),
                    )
                regions = session.analysis[1]
            sample = Image.fromarray(rgb)
            if not batch and session.region_masks[1] is not None:
                guard = session.region_masks[1].resize(sample.size)
        elif not batch:
            raise ValueError("Hãy mở ảnh có một khuôn mặt hoặc bật Hàng loạt.")
        if direct is not None:
            recipe = direct
            template = None
        else:
            initial = w.recipe
            dlg = ToolsDialog(w, initial, sample, lm, regions, batch, guard)
            if title:
                dlg.setWindowTitle("Tinh chỉnh · " + title)
            try:
                if not dlg.exec():
                    return
                recipe = dlg.recipe()
                template = dlg.template
                rules = dlg.rules
            finally:
                dlg.deleteLater()
        if batch:
            w.auto_regions.setChecked(True)
        else:
            from photomaster.core.layers import remap_edits

            # Use exactly the preview measurements for this image at export resolution.
            # Batch retains Auto flags and measures each new source separately.
            plan = (
                plan_edits(sample, regions, lm, recipe, rules if direct is None else None)
                if recipe.active
                else None
            )
            applied = plan.recipe if plan else recipe
            recipe = replace(applied, auto=recipe.auto)
            previous, masks = session.automatic, session.region_masks
            manual = session.layer_stack
            protection = session.region_masks[1]

            def full():
                src = entry.rgb()
                stack = (
                    build(src, key, regions, lm, applied, template, protection, plan=plan)
                    if recipe.active
                    else None
                )
                image = stack.compose(src) if stack else src
                updated, changed = remap_edits(previous, stack, manual, masks)
                if updated:
                    updated, image = updated.replay(image)
                preview = (
                    image.resize(sample.size, Image.Resampling.LANCZOS) if stack or manual else None
                )
                return stack, preview, updated, changed

            stack, preview, updated, changed = work(w, "Đang dựng các lớp ở kích thước gốc…", full)
            current = (
                session.local_identity if w.local else (session.document_id, session.document_state)
            )
            if key != current:
                raise ValueError("Ảnh đã đổi. Hãy mở lại.")
            session.automatic, session.layer_preview = stack, preview
            session.layer_stack = updated
            session.region_masks = changed
        w.recipe = recipe
        w.refresh_edits()
        w.portrait_hint.setToolTip("\n".join(plan.reasons) if not batch and plan else "")
        if not batch:
            w.record()
        return True
    except InterruptedError:
        return
