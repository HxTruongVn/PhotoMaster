from photomaster.core.portrait_tools import Recipe
from unittest import TestCase
from unittest.mock import patch
import csv, tempfile
from pathlib import Path
import numpy as np
from PIL import Image
from photomaster.core import body_regions as br
from photomaster.core.batch_regions import BatchRegions, ReviewRequired, begin_batch


class TestBody(TestCase):
    def setUp(self):
        self.lm = dict(lx=40, rx=60, ly=30, ry=30, chin_y=54, face_count=1)
        labels = np.zeros((110, 100), np.uint8)
        labels[10:55, 30:70] = 3
        labels[6:17, 30:70] = 1
        labels[56:] = 4
        labels[55:65, 43:57] = 2
        self.probs = np.eye(6, dtype=np.float32)[labels].transpose(2, 0, 1)
        self.points = ((0.1, 0.68, 0.9), (0.9, 0.68, 0.95))

    def test_masks(self):
        r = br.derive(self.probs, self.lm, self.points)
        self.assertFalse(r.warnings)
        for v in r.masks.values():
            self.assertTrue(v.any())
        self.assertFalse((r.masks["clothes"] & r.masks["protect"]).any())
        self.assertFalse((r.masks["left"] & r.masks["right"]).any())
        self.assertEqual(r.mask("face", (1000, 1100)).size, (1000, 1100))

    def test_reject(self):
        for lm in (None, dict(self.lm, face_count=2)):
            with self.assertRaises(ValueError):
                br.check_face(lm)
        for pts in ((), ((0.1, 0.7, 0.1), (0.9, 0.8, 1)), ((-0.1, 0.7, 1), (0.9, 0.8, 1))):
            r = br.derive(self.probs, self.lm, pts)
            self.assertTrue(r.warnings)
            self.assertFalse(r.masks["right"].any())

    def test_disabled(self):
        with patch.object(br, "prepare_models") as m:
            self.assertIsNone(begin_batch({}))
            m.assert_not_called()

    def test_report_and_mask(self):
        with tempfile.TemporaryDirectory() as folder:
            batch = BatchRegions(
                dict(
                    save_dir=folder,
                    auto_level=False,
                    manual_rot_override=False,
                    recipe=Recipe(shirt=-100),
                    strict_regions=True,
                    save_regions=True,
                )
            )
            source = Image.new("RGB", (100, 110), "blue")
            params = dict(
                final_rot_deg=0,
                final_eye_y_pc=0.3,
                final_dx_norm=0,
                final_dist_pc=0.1,
                spec=dict(w=100, h=110),
            )
            for i, pts in enumerate((self.points, ()), 1):
                batch.start(i, Path(folder) / f"Ảnh {i}.jpg")
                with patch.object(br, "analyze", return_value=br.derive(self.probs, self.lm, pts)):
                    try:
                        result = batch.process(source, np.asarray(source), self.lm, params).compose(
                            source
                        )
                        self.assertEqual(result.getpixel((40, 30)), source.getpixel((40, 30)))
                        self.assertNotEqual(result.getpixel((50, 80)), source.getpixel((50, 80)))
                        batch.record(output="output.jpg")
                    except ReviewRequired as e:
                        batch.record(str(e))
            self.assertEqual(len(batch.review), 1)
            with Image.open(batch.folder / "00001" / "missing_output.png") as gaps:
                self.assertEqual(gaps.getpixel((0, 0)), 255)
                self.assertEqual(gaps.getpixel((50, 50)), 0)
            with batch.report.open(encoding="utf-8-sig") as f:
                self.assertEqual(len(list(csv.reader(f))), 3)
