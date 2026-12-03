"""分辨率缩放 geometry.Scale 的离线单测（不连真机）。"""
import os
import unittest

from PIL import Image

from arktools.paradox.geometry import Scale

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
STATE = os.path.join(ROOT, "state")


class TestScaleBase(unittest.TestCase):
    def test_identity_1920x1080(self):
        sc = Scale(1920, 1080)
        self.assertEqual(sc.x(1920), 1920)
        self.assertEqual(sc.y(1080), 1080)
        self.assertEqual(sc.pt(60, 55), (60, 55))


class TestScale1280x720(unittest.TestCase):
    def test_scaled(self):
        sc = Scale(1280, 720)
        self.assertEqual(sc.x(1920), 1280)
        self.assertEqual(sc.y(1080), 720)
        self.assertEqual(sc.x(1100), round(1100 * 1280 / 1920))
        self.assertEqual(
            sc.pt(620, 850),
            (round(620 * 1280 / 1920), round(850 * 720 / 1080)),
        )


class TestScaleFromPng(unittest.TestCase):
    def test_from_png_1600x900(self):
        os.makedirs(STATE, exist_ok=True)
        p = os.path.join(STATE, "_test_geometry_1600x900.png")
        try:
            Image.new("RGB", (1600, 900), (0, 0, 0)).save(p)
            sc = Scale.from_png(p)
            self.assertEqual((sc.w, sc.h), (1600, 900))
            self.assertAlmostEqual(sc.sx, 1600 / 1920)
            self.assertAlmostEqual(sc.sy, 900 / 1080)
        finally:
            if os.path.exists(p):
                os.remove(p)


if __name__ == "__main__":
    unittest.main()
