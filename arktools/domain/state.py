"""状态持久化：记录已完成 / 最近一次结果的悖论关卡。

文件 JSON 结构：
    {"paradox": {stage_id: {"status": "success"|"failed"|"skipped", "ts": "..."}}}
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

_VALID_STATUS = ("success", "failed", "skipped")


def _now() -> str:
    """本地时间 ISO 字符串（秒级）。"""
    return datetime.now().isoformat(timespec="seconds")


class StateStore:
    """轻量状态存储；内存态修改后需显式 save() 落盘。"""

    def __init__(self, path: str):
        self.path = str(path)
        self._data: dict = self._read()

    # -- 读取 -------------------------------------------------------------
    def _read(self) -> dict:
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError, OSError):
            return {}
        if not isinstance(data, dict):
            return {}
        if not isinstance(data.get("paradox"), dict):
            data["paradox"] = {}
        return data

    def load(self) -> dict:
        """从磁盘重新读取（无文件/坏文件返回 {}）。"""
        self._data = self._read()
        return self._data

    def completed_ids(self) -> set[str]:
        """已标记完成（status=="success"）的 stage_id 集合。"""
        if self._data is None:
            self.load()
        paradox = self._data.get("paradox", {})
        return {
            sid
            for sid, rec in paradox.items()
            if isinstance(rec, dict) and rec.get("status") == "success"
        }

    # -- 写入 -------------------------------------------------------------
    def mark_completed(self, stage_id: str) -> None:
        self._set(stage_id, "success")

    def record_result(self, stage_id: str, status: str) -> None:
        if status not in _VALID_STATUS:
            raise ValueError(f"非法状态：{status!r}（应为 {_VALID_STATUS}）")
        self._set(stage_id, status)

    def _set(self, stage_id: str, status: str) -> None:
        if self._data is None:
            self._data = {}
        paradox = self._data.setdefault("paradox", {})
        rec = paradox.get(stage_id)
        if not isinstance(rec, dict):
            rec = {}
        rec["status"] = status
        rec["ts"] = _now()
        paradox[stage_id] = rec

    def save(self) -> None:
        if self._data is None:
            self._data = {"paradox": {}}
        parent = Path(self.path).parent
        parent.mkdir(parents=True, exist_ok=True)
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(self._data, f, ensure_ascii=False, indent=2)
