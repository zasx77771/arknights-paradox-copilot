"""Task 8 悖论编排 job 测试：dry-run 不碰 runner，execute 下发 ParadoxCopilot 并落状态。"""
import pathlib
import shutil
import unittest
import uuid
from dataclasses import replace

from arktools.config import load_config
from arktools.domain.models import Operator, Stage
from arktools.domain.state import StateStore
from arktools.jobs.paradox_job import run_paradox
from arktools.prts.level_catalog import LevelCatalog


class FakeRunner:
    """记录 run_tasks 调用，不真连 MAA。"""

    def __init__(self):
        self.calls = []

    def run_tasks(self, tasks):
        self.calls.append(tasks)


class FailingRunner:
    """记录调用后抛异常，用于验证失败路径。"""

    def __init__(self):
        self.calls = []

    def run_tasks(self, tasks):
        self.calls.append(tasks)
        raise RuntimeError("boom-battle-failed")


def make_catalog():
    return LevelCatalog(
        [Stage("x", "mem_demkni_1", "悖论模拟", "重装", "塞雷娅", "死路")]
    )


class TestJob(unittest.TestCase):
    def setUp(self):
        # 结果目录与状态文件都放在被 .gitignore 覆盖的 state/ 下，测后整体删除
        self.tmpdir = pathlib.Path("state") / f"_test_job_{uuid.uuid4().hex}"
        self.cfg = replace(
            load_config(None, _skip_maa_check=True), result_dir=str(self.tmpdir)
        )
        self.state_path = str(self.tmpdir / "s.json")

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_dry_run_no_battle(self):
        r = FakeRunner()
        st = StateStore(self.state_path)
        rep = run_paradox(
            self.cfg,
            client=None,
            runner=r,
            operators=[Operator("塞雷娅")],
            catalog=make_catalog(),
            resolve_copilot=lambda s: (1, "a.json"),
            state=st,
            dry_run=True,
        )
        self.assertEqual(r.calls, [])
        self.assertEqual(len(rep.to_run), 1)
        self.assertFalse(rep.executed)

    def test_execute_appends_paradox(self):
        r = FakeRunner()
        st = StateStore(self.state_path)
        rep = run_paradox(
            self.cfg,
            client=None,
            runner=r,
            operators=[Operator("塞雷娅")],
            catalog=make_catalog(),
            resolve_copilot=lambda s: (1, "a.json"),
            state=st,
            dry_run=False,
        )
        self.assertTrue(rep.executed)
        self.assertEqual(r.calls[0][0][0], "ParadoxCopilot")
        self.assertIn("mem_demkni_1", st.completed_ids())

    def test_report_json_written(self):
        r = FakeRunner()
        st = StateStore(self.state_path)
        run_paradox(
            self.cfg,
            client=None,
            runner=r,
            operators=[Operator("塞雷娅")],
            catalog=make_catalog(),
            resolve_copilot=lambda s: (1, "a.json"),
            state=st,
            dry_run=True,
        )
        self.assertTrue(self.tmpdir.exists())
        files = list(self.tmpdir.glob("*.json"))
        self.assertTrue(any(f.name.startswith("paradox_report") for f in files))

    def test_execute_failure_records_failed_not_raise(self):
        # run_tasks 抛异常：不外溢、executed 仍 True、error 非空、
        # 该 stage 不进 completed_ids（failed），报告已落盘。
        r = FailingRunner()
        st = StateStore(self.state_path)
        rep = run_paradox(
            self.cfg,
            client=None,
            runner=r,
            operators=[Operator("塞雷娅")],
            catalog=make_catalog(),
            resolve_copilot=lambda s: (1, "a.json"),
            state=st,
            dry_run=False,
        )
        self.assertTrue(rep.executed)
        self.assertTrue(rep.error)
        self.assertEqual(r.calls[0][0][0], "ParadoxCopilot")
        self.assertNotIn("mem_demkni_1", st.completed_ids())
        saved = st.load()
        self.assertEqual(saved["paradox"]["mem_demkni_1"]["status"], "failed")
        files = list(self.tmpdir.glob("*.json"))
        self.assertTrue(any(f.name.startswith("paradox_report") for f in files))


if __name__ == "__main__":
    unittest.main()
