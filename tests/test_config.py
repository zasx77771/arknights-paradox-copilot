"""Task 1 配置层测试：默认值、dry-run、缺少 MaaCore.dll 报错、环境变量覆盖。

注意：沙箱只允许写会话工作区，故所有临时目录建在工作区根内并清理。
"""
import json
import os
import pathlib
import shutil
import unittest
import uuid
from unittest import mock

from arktools.config import load_config, ConfigError, Config

REPO_ROOT = pathlib.Path(__file__).resolve().parents[1]


def _tmpdir(testcase: unittest.TestCase) -> str:
    """在工作区内建临时目录，并在用例结束后清理。

    不用 tempfile.mkdtemp：其 0o700 建的目录在本沙箱下不可再写入，
    os.makedirs 建的普通目录可写。
    """
    d = os.path.join(str(REPO_ROOT), ".tmp_cfg_" + uuid.uuid4().hex)
    os.makedirs(d, exist_ok=True)
    testcase.addCleanup(shutil.rmtree, d, True)
    return d


def _touch_maacore(d: str) -> None:
    with open(os.path.join(d, "MaaCore.dll"), "wb") as f:
        f.write(b"fake")


class TestConfig(unittest.TestCase):
    def test_defaults_have_dry_run_true(self):
        cfg = load_config(None, _skip_maa_check=True)
        self.assertTrue(cfg.dry_run)
        self.assertEqual(cfg.client_type, "Official")
        self.assertEqual(cfg.address, "127.0.0.1:16384")
        self.assertEqual(cfg.config_name, "MuMuEmulator12")
        self.assertEqual(cfg.touch_mode, "maatouch")
        self.assertEqual(cfg.result_dir, "results")
        self.assertEqual(cfg.cache_dir, "cache/copilot")
        self.assertEqual(cfg.state_path, "state/paradox_progress.json")

    def test_missing_maacore_raises(self):
        d = _tmpdir(self)
        with self.assertRaises(ConfigError):
            load_config(None, _maa_root_override=d)

    def test_maacore_present_passes(self):
        d = _tmpdir(self)
        _touch_maacore(d)
        cfg = load_config(None, _maa_root_override=d)
        self.assertEqual(cfg.maa_root, d)

    def test_env_overrides(self):
        d = _tmpdir(self)
        _touch_maacore(d)
        old = {k: os.environ.get(k) for k in ("MAA_ROOT", "MAA_ADB", "MAA_ADDR")}
        try:
            os.environ["MAA_ROOT"] = d
            os.environ["MAA_ADB"] = "C:/fake/adb.exe"
            os.environ["MAA_ADDR"] = "1.2.3.4:5555"
            cfg = load_config(None)
            self.assertEqual(cfg.maa_root, d)
            self.assertEqual(cfg.adb_path, "C:/fake/adb.exe")
            self.assertEqual(cfg.address, "1.2.3.4:5555")
        finally:
            for k, v in old.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

    def test_json_file_partial_merge(self):
        d = _tmpdir(self)
        _touch_maacore(d)
        p = os.path.join(d, "custom.json")
        with open(p, "w", encoding="utf-8") as f:
            json.dump({"maa_root": d, "dry_run": False, "client_type": "Bilibili"}, f)
        cfg = load_config(p)
        self.assertEqual(cfg.maa_root, d)
        self.assertFalse(cfg.dry_run)
        self.assertEqual(cfg.client_type, "Bilibili")
        # 未覆盖的字段用默认
        self.assertEqual(cfg.address, "127.0.0.1:16384")

    def test_base_dir_config_json_used_when_path_none(self):
        # path 为 None 时，程序基准目录下的 config.json 应被当作配置文件读取
        d = _tmpdir(self)
        with open(os.path.join(d, "config.json"), "w", encoding="utf-8") as f:
            json.dump({"address": "1.2.3.4:5555"}, f)
        with mock.patch("arktools.config.app_base_dir", return_value=d):
            cfg = load_config(_skip_maa_check=True)
        self.assertEqual(cfg.address, "1.2.3.4:5555")

    def test_no_config_json_falls_back_to_defaults(self):
        # 基准目录没有 config.json 时，维持原有默认（源码运行行为不变）
        d = _tmpdir(self)
        with mock.patch("arktools.config.app_base_dir", return_value=d):
            cfg = load_config(_skip_maa_check=True)
        self.assertEqual(cfg.address, "127.0.0.1:16384")


if __name__ == "__main__":
    unittest.main()
