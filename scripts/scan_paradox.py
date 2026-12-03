"""A1 只读扫描：进入「悖论模拟」标签页，识别 ○未通过，逐张点进详情/档案页 OCR 全名并可靠返回。

只读：绝不点「开始模拟」、不消耗任何游戏资源。
用法：python scripts/scan_paradox.py --max-cards 4
"""
import argparse
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from arktools.paradox.adb import AdbDriver  # noqa: E402
from arktools.paradox.geometry import Scale  # noqa: E402
from arktools.paradox.ocrgrid import run_ocr, analyze_status_grid, extract_big_name  # noqa: E402

STATE = os.path.join(ROOT, "state")
ROW_TAP_Y = {0: 330, 1: 800}
BACK_XY = (60, 55)


def status_cells(res):
    return [t for box, t, s in (res or []) if (t or "").strip() in ("已通过", "未通过")]


def wait_detail_name(d, png, tries=14, delay=0.7):
    """点开卡后轮询截图，直到离开网格(无未通过状态)且能取到大号中文名；返回名字或 None。"""
    for _ in range(tries):
        d.screencap(png)
        size = os.path.getsize(png) if os.path.exists(png) else 0
        if size < 800000:  # 明显是黑屏/过度帧，继续等
            time.sleep(delay)
            continue
        res = run_ocr(png)
        name = extract_big_name(res)
        cells = status_cells(res)
        if not cells and name and ("通过" not in name) and ("等级" not in name):
            return name
        time.sleep(delay)
    return None


def grid_cells(d, png):
    d.screencap(png)
    return analyze_status_grid(run_ocr(png))


def find_tab(d):
    p = os.path.join(STATE, "_tab.png")
    d.screencap(p)
    for box, text, score in run_ocr(p) or []:
        if "悖论" in (text or ""):
            return int(sum(q[0] for q in box) / 4), int(sum(q[1] for q in box) / 4)
    return None


def back_to_grid(d, sc):
    p = os.path.join(STATE, "_back.png")
    for _ in range(5):
        d.tap(*sc.pt(*BACK_XY))
        time.sleep(1.2)
        if grid_cells(d, p):
            return True
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--adb", default=r"D:\Program Files\Netease\MuMu\nx_main\adb.exe")
    ap.add_argument("--serial", default="127.0.0.1:16384")
    ap.add_argument("--max-cards", type=int, default=4)
    args = ap.parse_args()
    d = AdbDriver(args.adb, args.serial)
    _sz = os.path.join(STATE, "_sz.png")
    d.screencap(_sz)
    sc = Scale.from_png(_sz)

    gp = os.path.join(STATE, "_grid.png")
    cells = grid_cells(d, gp)
    if not any(c["status"] == "未通过" for c in cells):
        tab = find_tab(d)
        if tab:
            d.tap(*tab)
            time.sleep(1.3)
            cells = grid_cells(d, gp)

    failed = [c for c in cells if c["status"] == "未通过"]
    result = {"screen_cells": len(cells), "failed_on_screen": len(failed), "read": [], "errors": []}

    for c in failed[: args.max_cards]:
        y = sc.y(ROW_TAP_Y.get(c["row"], 330))
        d.tap(c["x"], y)
        det = os.path.join(STATE, f"_det_{c['row']}_{c['col']}.png")
        name = wait_detail_name(d, det)
        result["read"].append({"row": c["row"], "col": c["col"], "tap": [c["x"], y], "name": name})
        if not back_to_grid(d, sc):
            result["errors"].append({"row": c["row"], "col": c["col"], "err": "back_failed"})
            break

    with open(os.path.join(STATE, "_scan_result.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print("DONE failed=", len(failed), "read=", len(result["read"]), "errors=", len(result["errors"]))


if __name__ == "__main__":
    main()
