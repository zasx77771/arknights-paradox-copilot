"""Task 9 CLI 入口测试：参数解析与 main 在 mock 下返回 0。"""
import pathlib
import shutil
import unittest
import uuid
from unittest import mock

import arktools.cli as cli
from arktools.config import Config
from arktools.domain.models import ParadoxReport
from arktools.prts.level_catalog import LevelCatalog


def make_cfg(result_dir: pathlib.Path) -> Config:
    return Config(
        maa_root="x",
        adb_path="adb",
        address="127.0.0.1:16384",
        config_name="MuMuEmulator12",
        touch_mode="maatouch",
        client_type="Official",
        dry_run=True,
        result_dir=str(result_dir),
        cache_dir=str(result_dir / "cache"),
        state_path=str(result_dir / "state.json"),
    )


class FakeRunner:
    """假 MaaRunner：预设 last_oper_box，记录 run_tasks 调用。"""

    def __init__(self, last_oper_box=None, run_raises=False):
        self.last_oper_box = last_oper_box
        self.run_raises = run_raises
        self.tasks = None

    def run_tasks(self, tasks):
        self.tasks = tasks
        if self.run_raises:
            raise RuntimeError("boom")


class TestCollectOperators(unittest.TestCase):
    def test_normal_list_maps_to_operators(self):
        runner = FakeRunner(
            last_oper_box=[
                {"name": "阿米娅", "own": True, "elite": 2, "level": 90},
                {"name": "芬", "own": True, "elite": 0, "level": 30},
            ]
        )
        ops = cli.collect_operators(runner)
        self.assertEqual([o.name for o in ops], ["阿米娅", "芬"])
        self.assertEqual(ops[0].elite, 2)
        self.assertEqual(ops[1].level, 30)
        # 任务确实是 StartUp + OperBox
        self.assertEqual([t[0] for t in runner.tasks], ["StartUp", "OperBox"])

    def test_empty_oper_box_returns_empty_list(self):
        runner = FakeRunner(last_oper_box=[])
        self.assertEqual(cli.collect_operators(runner), [])

    def test_missing_fields_tolerant(self):
        runner = FakeRunner(
            last_oper_box=[
                {"name": "只有名字"},  # 缺 elite/level，默认 0
                {"id": "char_002_amiya", "level": 10},  # 无 name 退回 id
                {"elite": 1},  # 无 name/id，跳过
                "not-a-dict",  # 非字典，跳过
            ]
        )
        ops = cli.collect_operators(runner)
        self.assertEqual([o.name for o in ops], ["只有名字", "char_002_amiya"])
        self.assertEqual(ops[0].elite, 0)
        self.assertEqual(ops[0].level, 0)
        self.assertEqual(ops[1].level, 10)

    def test_run_tasks_failure_returns_empty(self):
        runner = FakeRunner(run_raises=True)
        self.assertEqual(cli.collect_operators(runner), [])


class TestCli(unittest.TestCase):
    def setUp(self):
        self.tmpdir = pathlib.Path("state") / f"_test_cli_{uuid.uuid4().hex}"
        self.tmpdir.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        shutil.rmtree(self.tmpdir, ignore_errors=True)

    def test_parser_default_is_dry_run(self):
        args = cli.build_parser().parse_args(["paradox"])
        self.assertFalse(args.execute)
        self.assertIsNone(args.config)
        self.assertIsNone(args.out)

    def test_parser_execute_flag(self):
        args = cli.build_parser().parse_args(["paradox", "--execute"])
        self.assertTrue(args.execute)

    def test_main_dry_run_returns_zero(self):
        cfg = make_cfg(self.tmpdir)
        rep = ParadoxReport(
            generated_at="2026-01-01T00:00:00",
            dry_run=True,
            to_run=[],
            skipped=[],
            executed=False,
        )
        fake_runner = mock.MagicMock()
        out_md = self.tmpdir / "report.md"
        with mock.patch.object(cli, "load_config", return_value=cfg), mock.patch.object(
            cli, "build_runner", return_value=fake_runner
        ), mock.patch.object(
            cli, "collect_operators", return_value=[]
        ), mock.patch.object(
            cli, "load_catalog", return_value=LevelCatalog([])
        ), mock.patch.object(
            cli, "run_paradox", return_value=rep
        ) as rp:
            rc = cli.main(["paradox", "--out", str(out_md)])
        self.assertEqual(rc, 0)
        self.assertTrue(rp.called)
        self.assertTrue(out_md.exists())


if __name__ == "__main__":
    unittest.main()
