"""悖论 OCR 网格与详情页取名的离线单测。

依赖 state/ 下的 fixture 截图（_s4.png 一整屏 16 张「未通过」，_s10.png 详情页
「假日威龙陈」）。fixture 缺失时用 skipUnless 跳过，避免 CI/换机报红。
RapidOCR 首次初始化较慢，属正常。
"""
import os
import unittest

from arktools.paradox.ocrgrid import analyze_status_grid, extract_big_name, run_ocr

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S4 = os.path.join(ROOT, "state", "_s4.png")
S10 = os.path.join(ROOT, "state", "_s10.png")


class TestStatusGrid(unittest.TestCase):
    @unittest.skipUnless(os.path.exists(S4), "缺少 fixture: state/_s4.png")
    def test_s4_all_fail_16_cells_8_cols(self):
        ocr = run_ocr(S4)
        cells = analyze_status_grid(ocr)
        self.assertEqual(len(cells), 16)
        self.assertTrue(all(c["status"] == "未通过" for c in cells))
        # 8 列
        self.assertEqual(len({c["col"] for c in cells}), 8)
        # 恰好 2 行，每行 8 张
        rows = sorted({c["row"] for c in cells})
        self.assertEqual(len(rows), 2)
        for r in rows:
            self.assertEqual(sum(1 for c in cells if c["row"] == r), 8)


class TestBigName(unittest.TestCase):
    @unittest.skipUnless(os.path.exists(S10), "缺少 fixture: state/_s10.png")
    def test_s10_big_name(self):
        ocr = run_ocr(S10)
        name = extract_big_name(ocr)
        self.assertIsNotNone(name)
        self.assertIn("假日", name)
        self.assertIn("威龙陈", name)


if __name__ == "__main__":
    unittest.main()
