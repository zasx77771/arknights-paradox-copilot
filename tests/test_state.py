"""Task 7 状态持久化测试：标记完成、落盘、重开读回。"""
import pathlib
import unittest
import uuid

from arktools.domain.state import StateStore


class TestState(unittest.TestCase):
    def setUp(self):
        # 临时文件放在被 .gitignore 覆盖的 state/ 下，测后删除
        self.dir = pathlib.Path("state")
        self.dir.mkdir(parents=True, exist_ok=True)
        self.path = str(self.dir / f"_test_{uuid.uuid4().hex}.json")

    def tearDown(self):
        p = pathlib.Path(self.path)
        if p.exists():
            p.unlink()

    def test_mark_completed_in_memory(self):
        st = StateStore(self.path)
        st.mark_completed("mem_demkni_1")
        self.assertIn("mem_demkni_1", st.completed_ids())

    def test_persist_and_reload(self):
        st = StateStore(self.path)
        st.mark_completed("mem_demkni_1")
        st.record_result("mem_demkni_1", "success")
        st.save()

        st2 = StateStore(self.path)
        self.assertIn("mem_demkni_1", st2.completed_ids())

    def test_missing_file_empty(self):
        p = str(self.dir / f"_test_{uuid.uuid4().hex}_none.json")
        st = StateStore(p)
        self.assertEqual(st.load(), {})
        self.assertEqual(st.completed_ids(), set())
        self.assertFalse(pathlib.Path(p).exists())

    def test_record_result_structure(self):
        st = StateStore(self.path)
        st.record_result("mem_demkni_1", "failed")
        st.save()
        data = StateStore(self.path).load()
        self.assertEqual(data["paradox"]["mem_demkni_1"]["status"], "failed")
        self.assertIn("ts", data["paradox"]["mem_demkni_1"])

    def test_record_result_rejects_bad_status(self):
        st = StateStore(self.path)
        with self.assertRaises(ValueError):
            st.record_result("x", "unknown")

    def test_completed_ids_only_success(self):
        # 只有 status=="success" 才算已完成；failed 不算
        st = StateStore(self.path)
        st.record_result("x", "failed")
        self.assertNotIn("x", st.completed_ids())
        st.mark_completed("y")
        self.assertIn("y", st.completed_ids())
        self.assertNotIn("x", st.completed_ids())


if __name__ == "__main__":
    unittest.main()
