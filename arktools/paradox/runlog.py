"""运行记录格式化：把一条 record 转成 (jsonl entry, human 行)。

纯逻辑、无设备依赖，可完全离线单测。
"""
from __future__ import annotations

import datetime


def format_entry(rec, ts=None):
    """把一条 record 转成 (jsonl_entry_dict, human_line_str)。

    - entry: {time, operator, stage_id, copilot_id, skill, success, error}
    - human: '[{ts}] {operator或?} | {stage_id或-} | 作业{copilot或-} | 技能{skill或-} | {status}'
      status: success is True→'已完成 ✓'; is False→'未完成 ✗'; 有 error→'跳过({error})'; 否则 '未完成'
    ts 省略时用当前时间 '%Y-%m-%d %H:%M:%S'。
    """
    rec = rec or {}
    if ts is None:
        ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    entry = {
        "time": ts,
        "operator": rec.get("operator"),
        "stage_id": rec.get("stage_id"),
        "copilot_id": rec.get("copilot_id"),
        "skill": rec.get("skill"),
        "success": rec.get("success"),
        "error": rec.get("error"),
    }

    success = rec.get("success")
    error = rec.get("error")
    if success is True:
        status = "已完成 ✓"
    elif success is False:
        status = "未完成 ✗"
    elif error:
        status = "跳过(" + str(error) + ")"
    else:
        status = "未完成"

    human = (
        f"[{ts}] {rec.get('operator') or '?'} | {rec.get('stage_id') or '-'} | "
        f"作业{rec.get('copilot_id') or '-'} | 技能{rec.get('skill') or '-'} | {status}"
    )
    return entry, human
