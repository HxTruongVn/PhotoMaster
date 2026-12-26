"""Commit complete edit states. Raster objects are shared, never copied by sliders."""

from dataclasses import replace
from pathlib import Path
from PIL import Image
from PySide6.QtWidgets import QFileDialog, QMessageBox
from photomaster.core import project


class EditMixin:
    def edit_key(self):
        s = self.session
        return s.local_identity if self.local else (s.document_id, s.document_state)

    def capture(self):
        s = self.session
        output = (
            self.combo.currentText(),
            self.dpi_input.text(),
            self.chk_cut.isChecked(),
            self.bg_mode.currentText(),
            self.hex_input.text(),
            self.physical.isChecked(),
            self.hair_fit.isChecked(),
            self.repair.isChecked(),
        )
        values = tuple(c.value() for c in self.sliders) + (
            output,
            self.chk_auto_level.isChecked(),
            s.rotation_overridden,
        )
        return (
            values,
            self.recipe,
            s.automatic,
            s.layer_stack,
            s.region_masks,
            s.mask_edit,
            s.layer_preview,
        )

    def restore_edit(self, state):
        values, self.recipe, auto, manual, masks, edited, preview = state
        s = self.session
        s.automatic, s.layer_stack, s.region_masks, s.mask_edit, s.layer_preview = (
            auto,
            manual,
            masks,
            edited,
            preview,
        )
        self.restoring = True
        try:
            choice, dpi, cut, bg, color, *extra = values[-3]
            physical, hair, repair = extra or (False, False, False)
            self.physical.setChecked(physical)
            self.hair_fit.setChecked(hair)
            self.repair.setChecked(repair)
            self.combo.setCurrentText(choice)
            self.dpi_input.setText(dpi)
            self.chk_cut.setChecked(cut)
            self.bg_mode._buttons[bg].setChecked(True)
            self.bg_mode._on_click(bg)
            self.hex_input.setText(color)
            self.chk_auto_level.blockSignals(True)
            self.chk_auto_level.setChecked(values[-2])
            self.chk_auto_level.blockSignals(False)
            for ctrl, value in zip(self.sliders, values):
                ctrl.setValue(value)
            s.rotation_overridden = values[-1]
        finally:
            self.restoring = False
        self.refresh_edits()

    def record(self):
        if self.restoring or (hasattr(self, "chk_batch") and self.chk_batch.isChecked()):
            return
        s = self.session
        current = self.capture()
        prev = s.history[-1] if s.history else None
        if not prev or prev[:2] != current[:2] or any(a is not b for a, b in zip(prev[2:], current[2:])):
            s.history.append(current)
            s.history = s.history[-60:]
            # Keep only a few distinct raster revisions even during long sessions.
            revisions = set()
            for i in range(len(s.history) - 1, -1, -1):
                revisions.add(tuple(map(id, s.history[i][2:])))
                if len(revisions) > self.max_revisions:
                    del s.history[: i + 1]
                    break
            s.future.clear()
        self.undo_btn.setEnabled(len(s.history) > 1)
        self.redo_btn.setEnabled(bool(s.future))

    def step(self, direction):
        if self._running or self._editing_mask or self._preview_grabbing:
            return
        if self.chk_batch.isChecked():
            return
        self.record()
        s = self.session
        if direction < 0 and len(s.history) > 1:
            s.future.append(s.history.pop())
        elif direction > 0 and s.future:
            s.history.append(s.future.pop())
        else:
            return
        self.restore_edit(s.history[-1])
        self.record()
        self._on_tune_preview_changed()

    def rekey_edits(self, key):
        """Photoshop can change history on selection alone. Keep undo states aligned."""
        s = self.session
        cache = {}

        def bind(obj):
            if obj is None:
                return None
            if id(obj) not in cache:
                cache[id(obj)] = (key, obj[1]) if isinstance(obj, tuple) else replace(obj, identity=key)
            return cache[id(obj)]

        def update(state):
            values, recipe, a, m, masks, edit, preview = state
            return values, recipe, bind(a), bind(m), masks, bind(edit), preview

        s.history = [update(t) for t in s.history]
        s.future = [update(t) for t in s.future]
        s.automatic, s.layer_stack, s.mask_edit = map(bind, (s.automatic, s.layer_stack, s.mask_edit))
        if s.analysis:
            s.analysis = (key, s.analysis[1])

    def remember_draft(self):
        key = self.edit_key()
        if not key or None in key or self.session.preview is None:
            return
        state = self.capture()
        if self.chk_batch.isChecked():
            state = (state[0], self.single_recipe, *state[2:])
        self.drafts[key] = state
        while len(self.drafts) > self.max_drafts:
            self.drafts.pop(next(iter(self.drafts)))

    def refresh_edits(self):
        s = self.session
        r = self.recipe
        batch = self.chk_batch.isChecked()
        neutral = []
        for name, ctrl in self.modes.items():
            ctrl.setChecked(name in r.auto)
            ctrl.setText(
                ctrl.property("base") + (" *" if getattr(r, name) and name not in r.auto else "")
            )
            ctrl.setToolTip("Tích để tính tự động. Kéo thanh để đặt mức tay (*). Bỏ tích để về 0.")
            slider = self.portrait_sliders[name]
            n = getattr(r, name)
            blocked = slider.blockSignals(True)
            slider.setValue(n)
            slider.blockSignals(blocked)
            dynamic = batch and name in r.auto
            self.portrait_values[name].display_value(n, dynamic)
            if not dynamic and name in r.auto and n == 0:
                neutral.append(ctrl.property("base"))
        self.portrait_hint.setText(
            "Auto tính từng ảnh. Kéo để đặt mức cố định cho cả thư mục."
            if batch
            else ("Giữ nguyên (0%) · " + ", ".join(neutral))
            if neutral
            else "Tích để tự động · Kéo để chỉnh tay (*)"
        )
        self.auto_btn.setText("Tinh chỉnh và trang phục…" + (" ✓" if r.active else ""))
        self.edit_mask_btn.setText("Sửa mask nền" + (" ✓" if s.mask_edit else ""))
        self.region_btn.setText(
            "Chỉnh vùng" + (f" ({len(s.layer_stack.layers)})" if s.layer_stack else "")
        )
        self.recipe_label.setText(
            " + ".join(
                label
                for on, label in [
                    (r.geometry or "balance" in r.auto, "Vai"),
                    (
                        r.light or r.hair or r.saturation or r.shirt or set(r.auto) - {"balance"},
                        "Màu",
                    ),
                    (r.garment, "Áo"),
                ]
                if on
            )
            or "Chưa chọn hiệu ứng"
        )

    def tune_portrait(self, name, value):
        changes = {name: value}
        active = tuple(k for k in self.recipe.auto if k != name)
        self.automatic_tools(replace(self.recipe, auto=active, **changes))
        self.refresh_edits()

    def reset_portrait(self, keys=None):
        keys = self.modes if keys is None else keys
        if any(k in self.recipe.auto or getattr(self.recipe, k) for k in keys):
            keep = tuple(k for k in self.recipe.auto if k not in keys)
            self.automatic_tools(replace(self.recipe, auto=keep, **dict.fromkeys(keys, 0)))
            self.refresh_edits()

    def reset_color(self):
        self.sld_bright_tune.setValue(0)
        self.sld_contrast_tune.setValue(0)
        self.reset_portrait(("light", "saturation", "hair"))
        self.record()

    def toggle_auto(self, name, checked):
        modes = tuple(k for k, c in self.modes.items() if c.isChecked())
        change = {name: 0}
        self.automatic_tools(replace(self.recipe, auto=modes, **change))
        self.refresh_edits()

    def automatic_tools(self, direct=None):
        from .automatic_tools import configure

        if self._running or self._editing_mask or self._preview_grabbing:
            return
        if isinstance(direct, bool):
            direct = None
        self.record()
        self._editing_mask = True
        try:
            configure(self, direct)
        except Exception as exc:
            QMessageBox.warning(self, "Tinh chỉnh", str(exc))
        finally:
            self._editing_mask = False
        self._on_tune_preview_changed()

    def validate_profile(self, choice, dpi, cut, bg, color, *extra):
        from photomaster.core.validation import validate_output

        if (
            not all(isinstance(v, str) and len(v) < 128 for v in (choice, dpi, bg, color))
            or len(extra) not in (0, 3)
            or any(type(v) is not bool for v in extra)
            or type(cut) != bool
            or bg not in self.bg_mode._buttons
        ):
            raise ValueError("Thông số nền hoặc khổ ảnh không hợp lệ")
        validate_output(
            dict(choice=choice, target_dpi=int(dpi), physical=bool(extra and extra[0])),
            photoshop=not self.local,
        )

    def project(self, saving):
        from .automatic_tools import work

        if self._running or self._editing_mask or self._preview_grabbing:
            return
        key = self.edit_key()
        entry = self.session.sources.get(key) if self.local else self._full_source(key)
        if not entry or self.session.preview is None or self.chk_batch.isChecked():
            self.set_status("Mở một ảnh và tắt Hàng loạt trước.", "orange")
            return
        self._editing_mask = True
        try:
            choose = QFileDialog.getSaveFileName if saving else QFileDialog.getOpenFileName
            path, _ = choose(self, "Dự án Photo Master", "", "Photo Master (*.pmproj)")
            if not path:
                return
            self.record()
            if saving:
                if not Path(path).suffix:
                    path += ".pmproj"
                state = self.capture()[:-1]
                self.validate_profile(*state[0][-3])
                # Atomic writes cannot be cancelled after commit.
                work(
                    self,
                    "Đang lưu các lớp…",
                    lambda: project.save(path, entry.rgb(), state),
                    cancellable=False,
                )
                self.set_status("Đã lưu chỉnh sửa · " + path, "green")
            else:
                size = self.session.preview.shape[1::-1]

                def read():
                    src = entry.rgb()
                    state = project.load(path, src, key)
                    for stack in state[2:4]:
                        if stack:
                            src = stack.compose(src)
                    preview = src.resize(size, Image.Resampling.LANCZOS) if any(state[2:4]) else None
                    return (*state, preview)

                state = work(self, "Đang kiểm tra ảnh gốc…", read)
                if key != self.edit_key() or len(state[0]) != len(self.sliders) + 3:
                    raise ValueError("Ảnh hoặc số thông số đã thay đổi")
                self.validate_profile(*state[0][-3])
                self.restore_edit(state)
                self.record()
                self._on_tune_preview_changed()
                self.set_status("Đã khôi phục chỉnh sửa", "green")
        except InterruptedError:
            pass
        except Exception as e:
            QMessageBox.warning(self, "Dự án", str(e))
        finally:
            self._editing_mask = False
