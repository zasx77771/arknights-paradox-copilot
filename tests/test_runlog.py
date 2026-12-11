"""runlog.format_entry 的纯逻辑单测：record → (jsonl entry, human 行)。"""
import unittest

from arktools.paradox.runlog import format_entry


class TestFormatEntry(unittest.TestCase):
    def test_success_true(self):
        entry, human = format_entry(
            {"operator": "阿米娅", "stage_id": "mem_x_1", "copilot_id": 111, "skill": 2, "success": True}
        )
        self.assertIs(entry["success"], True)
        self.assertIn("已完成 ✓", human)

    def test_success_false(self):
        entry, human = format_entry({"operator": "陈", "success": False})
        self.assertIs(entry["success"], False)
        self.assertIn("未完成 ✗", human)

    def test_error_without_success_is_skip(self):
        entry, human = format_entry({"operator": "凯尔希", "error": "network:xx"})
        self.assertIn("跳过(", human)
        self.assertIn("network:xx", human)
        self.assertIsNone(entry["success"])

    def test_human_defaults(self):
        _entry, human = format_entry({}, ts="2026-01-02 03:04:05")
        self.assertIn("[2026-01-02 03:04:05]", human)
        self.assertIn("?", human)  # operator 缺省
        self.assertIn("未完成", human)

    def test_entry_fields_and_ts(self):
        entry, human = format_entry(
            {"operator": "A", "stage_id": "S1", "copilot_id": 9, "skill": 1, "success": True},
            ts="2026-01-02 03:04:05",
        )
        self.assertEqual(entry["time"], "2026-01-02 03:04:05")
        self.assertEqual(entry["operator"], "A")
        self.assertEqual(entry["stage_id"], "S1")
        self.assertEqual(entry["copilot_id"], 9)
        self.assertEqual(entry["skill"], 1)
        self.assertIn("[2026-01-02 03:04:05]", human)


if __name__ == "__main__":
    unittest.main()
