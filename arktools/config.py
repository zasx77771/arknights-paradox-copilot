"""配置层：Config dataclass、默认值、load_config 加载合并与 MaaCore 校验。

约定：
- 缺省使用内置默认（与 config/default.json 内容一致）；
- 传入 path 时读该 JSON，并做「浅合并」——只覆盖给出的字段，其余沿用默认；
- 环境变量 MAA_ROOT / MAA_ADB / MAA_ADDR 覆盖对应字段；
- maa_root 目录下缺 MaaCore.dll 时抛 ConfigError（可被 _skip_maa_check 跳过）。
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

from arktools.paths import app_base_dir

# 内置默认值（与 config/default.json 保持一致）
DEFAULTS: dict = {
    "maa_root": r"D:\UserDocuments\Desktop\MAA-v4.10.5-win-x64",
    "adb_path": r"D:\Program Files\Netease\MuMu\nx_main\adb.exe",
    "address": "127.0.0.1:16384",
    "config_name": "MuMuEmulator12",
    "touch_mode": "maatouch",
    "client_type": "Official",
    "dry_run": True,
    "result_dir": "results",
    "cache_dir": "cache/copilot",
    "state_path": "state/paradox_progress.json",
}

# Config 的字段名集合，用于过滤 JSON 中的多余键
_FIELDS = tuple(DEFAULTS.keys())


class ConfigError(Exception):
    """配置缺失或不合法时抛出。"""


@dataclass
class Config:
    maa_root: str
    adb_path: str
    address: str
    config_name: str
    touch_mode: str
    client_type: str
    dry_run: bool
    result_dir: str
    cache_dir: str
    state_path: str


def _read_json(path: str) -> dict:
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except FileNotFoundError as e:
        raise ConfigError(f"配置文件不存在：{path}") from e
    except json.JSONDecodeError as e:
        raise ConfigError(f"配置文件不是合法 JSON：{path}：{e}") from e
    if not isinstance(data, dict):
        raise ConfigError(f"配置文件顶层必须是 JSON 对象：{path}")
    return data


def load_config(
    path: str | None = None,
    _skip_maa_check: bool = False,
    _maa_root_override: str | None = None,
) -> Config:
    """加载配置。

    Args:
        path: JSON 配置文件路径；None 表示使用内置默认。
        _skip_maa_check: 仅供测试——跳过 MaaCore.dll 存在性校验。
        _maa_root_override: 仅供测试——强制指定 maa_root（仍会走校验）。
    """
    data = dict(DEFAULTS)

    # path 未显式给出时，尝试使用「程序基准目录」下的 config.json
    # （打包后即 exe 同级目录；源码运行时仓库根无 config.json，行为保持不变）
    if path is None:
        candidate = os.path.join(app_base_dir(), "config.json")
        if os.path.isfile(candidate):
            path = candidate

    if path is not None:
        raw = _read_json(path)
        # 只接受已知字段，未知键忽略，避免上游多字段导致构造失败
        for k in _FIELDS:
            if k in raw:
                data[k] = raw[k]

    # 环境变量覆盖
    if os.environ.get("MAA_ROOT"):
        data["maa_root"] = os.environ["MAA_ROOT"]
    if os.environ.get("MAA_ADB"):
        data["adb_path"] = os.environ["MAA_ADB"]
    if os.environ.get("MAA_ADDR"):
        data["address"] = os.environ["MAA_ADDR"]

    # 测试专用 override（最高优先级）
    if _maa_root_override is not None:
        data["maa_root"] = _maa_root_override

    cfg = Config(**{k: data[k] for k in _FIELDS})

    if not _skip_maa_check:
        dll = Path(cfg.maa_root) / "MaaCore.dll"
        if not dll.is_file():
            raise ConfigError(
                f"maa_root 下未找到 MaaCore.dll：{dll}（请确认 MAA 目录正确，或用 MAA_ROOT 指定）"
            )

    return cfg
