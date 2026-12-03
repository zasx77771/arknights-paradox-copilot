"""Task 5 MaaCore 运行封装测试：不加载真 DLL，只验证纯函数与缺失校验。"""
import unittest
import uuid

from arktools.maa.runner import build_paradox_task, MaaRunner


class TestMaaRunner(unittest.TestCase):
    def test_build_paradox_task_object_form(self):
        t = build_paradox_task(
            [{"id": 1, "filename": "a.json"}, {"id": 2, "filename": "b.json"}]
        )
        self.assertEqual(
            t,
            {"list": [{"id": 1, "filename": "a.json"}, {"id": 2, "filename": "b.json"}]},
        )

    def test_build_paradox_task_keeps_only_id_and_filename(self):
        t = build_paradox_task([{"id": 9, "filename": "x.json", "extra": "drop"}])
        self.assertEqual(t, {"list": [{"id": 9, "filename": "x.json"}]})

    def test_load_missing_maacore_raises(self):
        # 用不存在的路径（无需创建），验证 load 先校验 MaaCore.dll
        missing = f"tests/_no_such_dir_{uuid.uuid4().hex}"
        with self.assertRaises(RuntimeError):
            MaaRunner(missing, "adb", "127.0.0.1:16384").load()


class FakeAsst:
    """假 Asst 实例：不加载 DLL，仅模拟 start/running/stop。"""

    def __init__(self, start_ok=True, running_always=False):
        self.start_ok = start_ok
        self.running_always = running_always
        self.appended = []
        self.stopped = False

    def append_task(self, name, params):
        self.appended.append((name, params))
        return len(self.appended)

    def start(self):
        return self.start_ok

    def running(self):
        return self.running_always

    def stop(self):
        self.stopped = True
        return True


class ConnectFake:
    """假 Asst：按预设序列返回 connect 结果并记录 config。"""

    def __init__(self, results):
        self.results = list(results)
        self.calls = []

    def connect(self, adb, addr, cfg):
        self.calls.append(cfg)
        return self.results.pop(0)


class TestMaaRunnerBehavior(unittest.TestCase):
    def _runner(self, **kw):
        r = MaaRunner("x", "adb", "addr", **kw)
        return r

    def test_run_tasks_success_no_raise(self):
        r = self._runner()
        fake = FakeAsst(start_ok=True, running_always=False)
        r._asst = fake
        r.run_tasks([("X", {})])
        self.assertEqual(fake.appended[0][0], "X")

    def test_run_tasks_start_failure_raises(self):
        r = self._runner()
        r._asst = FakeAsst(start_ok=False)
        with self.assertRaises(RuntimeError):
            r.run_tasks([("X", {})])

    def test_run_tasks_timeout_stops_and_raises(self):
        r = self._runner()
        fake = FakeAsst(start_ok=True, running_always=True)
        r._asst = fake
        r.run_timeout = -1  # 立即超时
        with self.assertRaises(RuntimeError):
            r.run_tasks([("X", {})])
        self.assertTrue(fake.stopped)

    def test_connect_success_first_try(self):
        r = self._runner(config_name="MuMuEmulator12")
        fake = ConnectFake([True])
        r._asst = fake
        self.assertTrue(r.connect())
        self.assertEqual(fake.calls, ["MuMuEmulator12"])

    def test_connect_falls_back_to_general(self):
        r = self._runner(config_name="MuMuEmulator12")
        fake = ConnectFake([False, True])
        r._asst = fake
        self.assertTrue(r.connect())
        self.assertEqual(fake.calls, ["MuMuEmulator12", "General"])

    def test_connect_both_fail_returns_false(self):
        r = self._runner(config_name="MuMuEmulator12")
        fake = ConnectFake([False, False])
        r._asst = fake
        self.assertFalse(r.connect())


class TestOperBoxCallback(unittest.TestCase):
    """Task 10：合成回调数据验证 OperBox 结果的捕获与解析。"""

    def _runner(self):
        # 不 load()，直接构造对象调用纯方法
        return MaaRunner("x", "adb", "addr")

    def test_operbox_callback_fills_last_oper_box(self):
        r = self._runner()
        details = {
            "taskchain": "OperBox",
            "class": "OperBoxTask",
            "what": "OperBoxInfo",
            "details": {
                "done": True,
                "all_opers": [
                    {"id": "char_002_amiya", "name": "阿米娅", "own": True, "rarity": 5},
                ],
                "own_opers": [
                    {
                        "id": "char_002_amiya",
                        "name": "阿米娅",
                        "own": True,
                        "elite": 2,
                        "level": 90,
                        "potential": 6,
                        "rarity": 5,
                    },
                    {
                        "id": "char_123_fang",
                        "name": "芬",
                        "own": True,
                        "elite": 0,
                        "level": 30,
                        "potential": 1,
                        "rarity": 3,
                    },
                ],
            },
            "uuid": "u",
        }
        r._handle_message(20003, details)
        self.assertIsNotNone(r.last_oper_box)
        self.assertEqual(len(r.last_oper_box), 2)
        self.assertEqual(r.last_oper_box[0]["name"], "阿米娅")
        self.assertEqual(r.last_oper_box[0]["elite"], 2)
        self.assertEqual(r.last_oper_box[1]["level"], 30)
        # 消息缓存保留 what
        self.assertEqual(r.messages[-1]["what"], "OperBoxInfo")

    def test_operbox_detected_by_array_without_what(self):
        # what 缺失，但 details 里带 own_opers，也应识别
        r = self._runner()
        details = {"details": {"own_opers": [{"name": "能天使", "elite": 1, "level": 50}]}}
        r._handle_message(20003, details)
        self.assertEqual(len(r.last_oper_box), 1)
        self.assertEqual(r.last_oper_box[0]["name"], "能天使")

    def test_operbox_tolerant_key_names(self):
        # 非标准键名 opers 也能取到（宽容解析）
        r = self._runner()
        r._handle_message(20003, {"what": "OperBoxInfo", "details": {"opers": [{"name": "德克萨斯"}]}})
        self.assertEqual(r.last_oper_box, [{"name": "德克萨斯"}])

    def test_operbox_missing_fields_does_not_crash(self):
        # 只有 done、没有干员数组：不崩，last_oper_box 保持 None
        r = self._runner()
        r._handle_message(20003, {"what": "OperBoxInfo", "details": {"done": False}})
        self.assertIsNone(r.last_oper_box)

    def test_progress_empty_array_does_not_overwrite(self):
        r = self._runner()
        r._handle_message(
            20003,
            {"what": "OperBoxInfo", "details": {"done": True, "own_opers": [{"name": "幽灵鲨"}]}},
        )
        # 识别中途回传空数组，不应覆盖已有结果
        r._handle_message(20003, {"what": "OperBoxInfo", "details": {"done": False, "own_opers": []}})
        self.assertEqual(r.last_oper_box, [{"name": "幽灵鲨"}])

    def test_non_operbox_message_ignored(self):
        r = self._runner()
        r._handle_message(20003, {"what": "StageDrops", "details": {"drops": []}})
        self.assertIsNone(r.last_oper_box)
        self.assertEqual(r.messages[-1]["what"], "StageDrops")

    def test_on_callback_decodes_utf8_bytes(self):
        # 验证 bytes -> json -> dict 的解码链路
        import json

        r = self._runner()
        payload = json.dumps(
            {"what": "OperBoxInfo", "details": {"own_opers": [{"name": "银灰", "elite": 2, "level": 80}]}},
            ensure_ascii=False,
        ).encode("utf-8")
        r._on_callback(20003, payload, None)
        self.assertEqual(len(r.last_oper_box), 1)
        self.assertEqual(r.last_oper_box[0]["name"], "银灰")

    def test_on_callback_bad_payload_does_not_crash(self):
        r = self._runner()
        r._on_callback(20003, b"not-json", None)
        self.assertIsNone(r.last_oper_box)


class TestCallbackWrapping(unittest.TestCase):
    """回归：Asst 回调必须包成 Asst.CallBackType(CFUNCTYPE)，不能直接传 bound method。

    不创建 Asst 实例、不加载 DLL，仅验证包裹本身可用。
    """

    def test_callbacktype_wraps_python_callable(self):
        from asst.asst import Asst

        called = {}

        def cb(msg, details, arg):
            called["msg"] = msg
            called["details"] = details
            called["arg"] = arg

        wrapped = Asst.CallBackType(cb)  # 可构造即证明不是 CDLL 才有的类型
        wrapped(20003, b'{"what":"OperBoxInfo"}', None)  # 直接调用，验证转发
        self.assertEqual(called["msg"], 20003)
        self.assertEqual(called["details"], b'{"what":"OperBoxInfo"}')
        self.assertIsNone(called["arg"])

    def test_bound_method_wrapping_drives_parse(self):
        # 用真实 MaaRunner 的 _on_callback 做包裹，端到端验证 last_oper_box 被填充
        import json

        from asst.asst import Asst

        r = MaaRunner("x", "adb", "addr")
        cb = Asst.CallBackType(r._on_callback)
        cb(
            20003,
            json.dumps(
                {"what": "OperBoxInfo", "details": {"own_opers": [{"name": "夜莺", "elite": 2, "level": 80}]}},
                ensure_ascii=False,
            ).encode("utf-8"),
            None,
        )
        self.assertEqual(r.last_oper_box[0]["name"], "夜莺")
        self.assertEqual(r.last_oper_box[0]["elite"], 2)

    def test_callback_with_none_details_does_not_crash(self):
        # c_char_p 传 None 时，_on_callback 收到 None 也不能崩
        from asst.asst import Asst

        r = MaaRunner("x", "adb", "addr")
        cb = Asst.CallBackType(r._on_callback)
        cb(0, None, None)
        self.assertIsNone(r.last_oper_box)


if __name__ == "__main__":
    unittest.main()
