"""验证导航：主界面→干员→悖论标签，截一张网格图供人工核对。"""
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

d = AdbDriver(ADB, SERIAL)
d.tap(1370, 430)  # 主界面「干员」
time.sleep(2.0)
p = os.path.join(STATE, "_op.png")
d.screencap(p)
res = run_ocr(p)
tab = None
for box, text, score in res or []:
    if "悖论" in (text or ""):
        tab = (int(sum(q[0] for q in box) / 4), int(sum(q[1] for q in box) / 4))
        break
if tab:
    d.tap(*tab)
    time.sleep(1.5)
d.screencap(os.path.join(STATE, "_vgrid.png"))
print("done tab=", tab)
