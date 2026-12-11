"""持久化跳过名单：跨运行记录「失败达 2 次」的干员 stage_id。

纯逻辑 + 文件 IO，不依赖设备 / OCR / adb，可完全离线单测。

数据形态（JSON 对象）::

    {
      "mem_xxx_1": {"operator": "阿米娅", "fails": 2, "time": "2026-12-11 10:00:00"}
    }
"""
import datetime
import json
import os


def load_skip(path) -> dict:
    """读名单；文件不存在 / 损坏 / 非 dict → 返回 {}。"""
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return {}
    if not isinstance(data, dict):
        return {}
    return data


def save_skip(path, data) -> None:
    """写名单（确保父目录存在，utf-8，ensure_ascii=False, indent=2）。"""
    parent = os.path.dirname(os.path.abspath(path))
    if parent:
        os.makedirs(parent, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def _now() -> str:
    return datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def add_skip(data, stage_id, operator=None, fails=2, ts=None) -> dict:
    """upsert 一个 stage_id 条目（保留/更新 operator、fails、time），返回 data。

    - operator 给了才更新，省略（None）时保留原值；
    - fails 每次覆盖为传入值；
    - time 省略时写入当前时间。
    """
    if data is None:
        data = {}
    entry = data.get(stage_id, {})
    if operator is not None:
        entry["operator"] = operator
    entry["fails"] = fails
    entry["time"] = ts if ts is not None else _now()
    data[stage_id] = entry
    return data


def remove_skip(data, stage_id) -> dict:
    """删除该 stage_id，返回 data。"""
    if data is None:
        data = {}
    data.pop(stage_id, None)
    return data
