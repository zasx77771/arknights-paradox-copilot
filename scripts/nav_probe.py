"""导航探针：OCR 定位顶部「悖论模拟」标签并点击，输出诊断 JSON。

用法：python scripts/nav_probe.py
"""
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from arktools.paradox.adb import AdbDriver  # noqa: E402
from arktools.paradox.ocrgrid import run_ocr  # noqa: E402

ADB = r"D:\Program Files\Netease\MuMu\nx_main\adb.exe"
SERIAL = "127.0.0.1:16384"
STATE = os.path.join(ROOT, "state")
os.makedirs(STATE, exist_ok=True)


def tokens(res, ymax=None):
    out = []
    for box, text, score in res or []:
        t = (text or "").strip()
        if not t:
            continue
        cx = sum(p[0] for p in box) / 4.0
        cy = sum(p[1] for p in box) / 4.0
        if ymax is not None and cy > ymax:
            continue
        out.append({"text": t, "cx": round(cx), "cy": round(cy), "score": round(score, 2)})
    return out


def main():
    d = AdbDriver(ADB, SERIAL)
    p1 = os.path.join(STATE, "_nav1.png")
    d.screencap(p1)
    res1 = run_ocr(p1)
    top = tokens(res1, ymax=140)

    target = None
    for tk in top:
        if "悖论" in tk["text"]:
            target = tk
            break
    result = {"top_tokens": top, "target": target}

    if target is None:
        result["action"] = "NO_TAB_FOUND"
        with open(os.path.join(STATE, "_nav.json"), "w", encoding="utf-8") as f:
            json.dump(result, f, ensure_ascii=False, indent=2)
        print("NO_TAB_FOUND")
        return

    d.tap(target["cx"], target["cy"])
    time.sleep(1.3)
    p2 = os.path.join(STATE, "_nav2.png")
    d.screencap(p2)
    res2 = run_ocr(p2)
    statuses = [t for t in tokens(res2) if t["text"] in ("已通过", "未通过")]
    result["action"] = "TAPPED"
    result["after_status_count"] = len(statuses)
    result["after_status_sample"] = statuses[:4]
    result["after_top_tokens"] = tokens(res2, ymax=140)
    with open(os.path.join(STATE, "_nav.json"), "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print("OK status_count=", len(statuses), "tap=", target["cx"], target["cy"])


if __name__ == "__main__":
    main()
