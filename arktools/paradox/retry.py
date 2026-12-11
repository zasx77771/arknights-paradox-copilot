"""失败重试的纯逻辑：按 key 记录失败次数，判断是否已达上限（应跳过）。

不依赖设备 / OCR / adb，可完全离线单测。
"""


def count_attempt(attempts: dict, key, max_attempts: int = 2) -> bool:
    """记录一次失败尝试并返回是否已达上限（应跳过）。

    第 1 次调用：attempts[key]=1，返回 False（未达上限，可再试）；
    第 max_attempts 次：返回 True。
    """
    n = attempts.get(key, 0) + 1
    attempts[key] = n
    return n >= max_attempts


def order_failed(cells, skip):
    """候选未通过卡片：过滤掉 已通过 与 (row,col) 在 skip 中的，按 (col, row) 升序（按列优先）返回。"""
    out = [c for c in (cells or []) if c.get("status") == "未通过" and (c["row"], c["col"]) not in skip]
    out.sort(key=lambda c: (c["col"], c["row"]))
    return out
