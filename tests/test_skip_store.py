"""持久化跳过名单（skip_store）纯逻辑 + 文件 IO 单测。

覆盖：load_skip 缺失/坏 JSON 兜底、save/load 往返、add_skip upsert、remove_skip。
沙箱只允许写会话工作区，故临时目录建在工作区根内并清理（同 tests/test_config.py）。
"""
import json
import os
import pathlib
import shutil
import unittest
import uuid

from arktools.paradox.skip_store import load_skip, save_skip, add_skip, remove_skip

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]


def _tmpdir(testcase: unittest.TestCase) -> str:
    """在工作区内建临时目录，并在用例结束后清理。

    不用 tempfile.mkdtemp：其 0o700 建的目录在本沙箱下不可再写入，
    os.makedirs 建的普通目录可写。
    """
    d = os.path.join(str(REPO_ROOT), ".tmp_skip_" + uuid.uuid4().hex)
    os.makedirs(d, exist_ok=True)
    testcase.addCleanup(shutil.rmtree, d, True)
    return d


class TestLoadSave(unittest.TestCase):
    def test_load_missing_returns_empty(self):
        # 文件不存在 → {}
        d = _tmpdir(self)
        self.assertEqual(load_skip(os.path.join(d, "nope.json")), {})

    def test_save_then_load_roundtrip(self):
        # 写后读回内容一致
        d = _tmpdir(self)
        p = os.path.join(d, "sub", "skip.json")
        data = {
            "mem_a_1": {"operator": "阿米娅", "fails": 2, "time": "2026-12-11 10:00:00"},
            "mem_b_1": {"operator": "陈", "fails": 3, "time": "2026-12-11 11:00:00"},
        }
        save_skip(p, data)
        self.assertTrue(os.path.exists(p))
        self.assertEqual(load_skip(p), data)

    def test_load_bad_json_returns_empty(self):
        # 写入坏 JSON → load 兜底 {}（不抛异常）
        d = _tmpdir(self)
        p = os.path.join(d, "bad.json")
        with open(p, "w", encoding="utf-8") as f:
            f.write("{not valid json")
        self.assertEqual(load_skip(p), {})

    def test_load_non_dict_returns_empty(self):
        # 合法 JSON 但不是 dict（如 list）→ {}
        d = _tmpdir(self)
        p = os.path.join(d, "list.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump([1, 2, 3], f)
        self.assertEqual(load_skip(p), {})


class TestAddRemove(unittest.TestCase):
    def test_add_new_entry(self):
        data = {}
        out = add_skip(data, "mem_a_1", operator="阿米娅", fails=2)
        self.assertIs(out, data)
        self.assertIn("mem_a_1", data)
        self.assertEqual(data["mem_a_1"]["operator"], "阿米娅")
        self.assertEqual(data["mem_a_1"]["fails"], 2)
        self.assertIn("time", data["mem_a_1"])

    def test_add_updates_same_stage_id(self):
        # 同名 stage_id 再次 add 覆盖 fails（upsert）
        data = {}
        add_skip(data, "mem_a_1", operator="阿米娅", fails=2)
        add_skip(data, "mem_a_1", operator="阿米娅", fails=3)
        self.assertEqual(data["mem_a_1"]["fails"], 3)
        self.assertEqual(len(data), 1)

    def test_add_preserves_operator_when_none(self):
        # operator 省略时保留已有 operator
        data = {}
        add_skip(data, "mem_a_1", operator="阿米娅", fails=2)
        add_skip(data, "mem_a_1", fails=4)
        self.assertEqual(data["mem_a_1"]["operator"], "阿米娅")
        self.assertEqual(data["mem_a_1"]["fails"], 4)

    def test_add_custom_ts(self):
        data = {}
        add_skip(data, "mem_a_1", operator="阿米娅", fails=2, ts="2099-01-01 00:00:00")
        self.assertEqual(data["mem_a_1"]["time"], "2099-01-01 00:00:00")

    def test_remove_existing(self):
        data = {}
        add_skip(data, "mem_a_1", operator="阿米娅", fails=2)
        add_skip(data, "mem_b_1", operator="陈", fails=2)
        out = remove_skip(data, "mem_a_1")
        self.assertIs(out, data)
        self.assertNotIn("mem_a_1", data)
        self.assertIn("mem_b_1", data)

    def test_remove_missing_is_noop(self):
        data = {"mem_a_1": {"fails": 2}}
        remove_skip(data, "mem_x_1")
        self.assertEqual(data, {"mem_a_1": {"fails": 2}})


if __name__ == "__main__":
    unittest.main()
