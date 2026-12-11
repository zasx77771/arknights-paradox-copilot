"""失败重试纯逻辑单测：count_attempt 记录失败次数并判断是否达上限。

不触达设备/OCR/adb，可完全离线运行。
"""
import unittest

from arktools.paradox.retry import count_attempt, order_failed


class TestCountAttempt(unittest.TestCase):
    def test_first_failure_not_reached_limit(self):
        # 第 1 次失败：记 1，未达默认上限 2 → 返回 False（可再试一次）
        attempts = {}
        self.assertFalse(count_attempt(attempts, "k"))
        self.assertEqual(attempts["k"], 1)

    def test_second_failure_reached_limit(self):
        # 第 2 次失败：记 2，达到默认上限 → 返回 True（应跳过）
        attempts = {}
        count_attempt(attempts, "k")
        self.assertTrue(count_attempt(attempts, "k"))
        self.assertEqual(attempts["k"], 2)

    def test_keys_are_independent(self):
        # 不同 key 互不影响
        a = {}
        self.assertFalse(count_attempt(a, "x"))
        self.assertFalse(count_attempt(a, "y"))
        self.assertTrue(count_attempt(a, "x"))
        self.assertEqual(a["x"], 2)
        self.assertEqual(a["y"], 1)

    def test_custom_max_attempts(self):
        # max_attempts=3：前两次 False，第三次 True
        attempts = {}
        self.assertFalse(count_attempt(attempts, "k", max_attempts=3))
        self.assertFalse(count_attempt(attempts, "k", max_attempts=3))
        self.assertTrue(count_attempt(attempts, "k", max_attempts=3))
        self.assertEqual(attempts["k"], 3)


class TestOrderFailed(unittest.TestCase):
    def test_column_first_order(self):
        # 按列优先：(col,row) 升序 → (0,0),(1,0),(0,1),(1,1)
        cells = [
            {"row": 0, "col": 0, "status": "未通过"},
            {"row": 0, "col": 1, "status": "未通过"},
            {"row": 1, "col": 0, "status": "未通过"},
            {"row": 1, "col": 1, "status": "未通过"},
        ]
        got = [(c["row"], c["col"]) for c in order_failed(cells, set())]
        self.assertEqual(got, [(0, 0), (1, 0), (0, 1), (1, 1)])

    def test_skip_excludes_cell(self):
        # skip 中的 (row,col) 被过滤
        cells = [
            {"row": 0, "col": 0, "status": "未通过"},
            {"row": 1, "col": 0, "status": "未通过"},
        ]
        got = [(c["row"], c["col"]) for c in order_failed(cells, {(0, 0)})]
        self.assertEqual(got, [(1, 0)])

    def test_passed_status_filtered(self):
        # 已通过 的格不进入候选
        cells = [
            {"row": 0, "col": 0, "status": "已通过"},
            {"row": 1, "col": 0, "status": "未通过"},
        ]
        got = [(c["row"], c["col"]) for c in order_failed(cells, set())]
        self.assertEqual(got, [(1, 0)])

    def test_empty_input(self):
        self.assertEqual(order_failed([], set()), [])
        self.assertEqual(order_failed(None, set()), [])


if __name__ == "__main__":
    unittest.main()
