from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import json
import numpy as np
from PIL import Image
from photomaster.core import portrait_rules as rules
from photomaster.core.portrait_tools import Recipe, build, plan_edits
from photomaster.core.body_regions import Regions
from photomaster.core.batch_regions import BatchRegions
from photomaster.photoshop.portrait import export


class Rules(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        local = patch.object(rules, "LOCAL", self.d / "user.json")
        local.start()
        self.addCleanup(local.stop)
        self.src = Image.new("RGB", (64, 64), (70, 60, 50))
        y, x = np.indices((64, 64))
        masks = {
            k: v.astype("uint8") * 255
            for k, v in {
                "face": (y < 30) & (y > 8),
                "neck": (y >= 30) & (y < 34),
                "protect": y < 34,
                "clothes": y >= 34,
                "hair": y <= 8,
            }.items()
        }
        self.reg = Regions(masks, [], ((10, 40, 1), (54, 45, 1)), 0.95)
        self.lm = dict(lx=20, rx=40, ly=10, ry=10, chin_y=30)

    def test_local_and_batch_snapshot(self):
        path = rules.editable_file()
        data = rules.load_rules()
        data["light"]["max_change_pct"] = 5
        path.write_text(json.dumps(data))
        recipe = Recipe(auto=("light",))
        batch = BatchRegions(
            dict(
                save_dir=self.d,
                recipe=recipe,
                save_regions=False,
                auto_level=False,
                manual_rot_override=False,
            )
        )
        data["light"]["max_change_pct"] = 8
        path.write_text(json.dumps(data))
        self.assertEqual(plan_edits(self.src, self.reg, self.lm, recipe).recipe.light, 8)
        self.assertEqual(plan_edits(self.src, self.reg, self.lm, Recipe(light=17)).recipe.light, 17)
        self.assertEqual(rules.editable_file(), path)
        with patch("photomaster.core.body_regions.analyze", return_value=self.reg):
            for i, color, value in [(1, "white", -5), (2, "gray", 5)]:
                batch.start(i, "a.jpg")
                stack = batch.process(
                    Image.new("RGB", (64, 64), color), np.asarray(self.src), self.lm, {}, photoshop=True
                )
                self.assertEqual(stack.layers[0].adjustment[1], value)
                self.assertIsNone(stack.layers[0].rgb)
                batch.record()
        self.assertIn("Sáng da", batch.report.read_text(encoding="utf-8-sig"))

    def test_invalid(self):
        p = rules.editable_file()
        data = rules.load_rules()
        for key, val in [("target_min", 200), ("max_change_pct", True), ("unknown", 5), ("mask_min", 0)]:
            invalid = dict(data, light=dict(data["light"], **{key: val}))
            p.write_text(json.dumps(invalid))
            with self.assertRaisesRegex(ValueError, "user.json"):
                rules.load_rules()
        p.write_text('{"schema":1,"schema":2}')
        with self.assertRaisesRegex(ValueError, "Trùng"):
            rules.load_rules()

    def test_two_executors(self):
        recipe = Recipe(light=7, saturation=-4, hair=20, shirt=-12, balance=75)
        plan = plan_edits(self.src, self.reg, self.lm, recipe)
        local = build(self.src, (), self.reg, self.lm, recipe, plan=plan)
        self.assertNotEqual(local.compose(self.src).tobytes(), self.src.tobytes())
        with patch("photomaster.standalone.portrait.render_adjustment", side_effect=AssertionError()):
            ps = build(self.src, (), self.reg, self.lm, recipe, plan=plan, photoshop=True)
            payload = export(ps, self.d)
        self.assertEqual(
            [item["operation"] for item in payload],
            ["shoulderWarp", "saturation", "exposureCurve", "saturation", "exposureCurve"],
        )
        self.assertEqual(payload, export(local, self.d))
        self.assertFalse(list(self.d.glob("*.rgb")))
        for item, layer in zip(payload, local.layers):
            self.assertEqual(Path(item["alpha"]).read_bytes(), layer.mask.tobytes())

    def test_safety(self):
        data = rules.load_rules()
        data["balance"]["reject_above_span_pct"] = 5
        with self.assertRaisesRegex(ValueError, "Vai"):
            plan_edits(self.src, self.reg, self.lm, Recipe(balance=100), data)
        data["hair"]["min_pixels"] = 1000
        with self.assertRaisesRegex(ValueError, "hair"):
            plan_edits(self.src, self.reg, self.lm, Recipe(auto=("hair",)), data)
        data["garment"]["max_margin_pct"] = 3
        with self.assertRaisesRegex(ValueError, "biên"):
            plan_edits(self.src, self.reg, self.lm, Recipe(garment="a.png", margin=4), data)
