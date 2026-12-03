"""悖论「点一个做一个」流式循环（dry-run）。名字识别=中文模糊 + 英文代号 双信号。

规则：英文代号匹配>=0.85 采信；否则中文模糊>=0.4 采信；都不达阈值→未识别(安全跳过，不认错)。
dry-run 绝不点「开始模拟」。
"""
import argparse
import difflib
import json
import os
import sys
import time

import numpy as np
from PIL import Image
from rapidocr_onnxruntime import RapidOCR

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from arktools.paradox.adb import AdbDriver  # noqa: E402
from arktools.paradox.geometry import Scale  # noqa: E402
from arktools.paradox.ocrgrid import run_ocr, analyze_status_grid  # noqa: E402
from arktools.prts.level_catalog import load_catalog  # noqa: E402
from arktools.prts.copilot_repo import first_matching_copilot_id  # noqa: E402
from arktools.prts.http import PrtsError  # noqa: E402

ENGINE = RapidOCR()
STATE = os.path.join(ROOT, "state")
ROW_TAP_Y = {0: 330, 1: 800}
BACK_XY = (60, 55)
HOME_XY = (320, 55)


def box_h(box):
    return max(p[1] for p in box) - min(p[1] for p in box)


def status_tokens(res):
    return [t for _b, t, _s in (res or []) if (t or "").strip() in ("已通过", "未通过")]


def crop_names(png):
    """裁剪详情页左下名字区放大2x，读回 (中文名, 英文名)。"""
    img = Image.open(png).convert("RGB")
    W, H = img.size
    c = img.crop((0, int(H * 0.58), int(W * 0.65), H))
    c = c.resize((c.width * 2, c.height * 2), Image.LANCZOS)
    arr = np.array(c)[:, :, ::-1]
    res, _ = ENGINE(arr)
    cn = en = None
    cnh = enh = 0
    for box, text, score in res or []:
        t = (text or "").strip()
        if not t:
            continue
        h = box_h(box)
        if any("\u4e00" <= ch <= "\u9fff" for ch in t):
            if "模拟" not in t and "开始" not in t and h > cnh:
                cnh = h
                cn = t
        elif len(t) >= 3 and all((("a" <= ch.lower() <= "z") or ch in " '-.") for ch in t):
            if h > enh:
                enh = h
                en = t
    return cn, en


def code_of(stage_id):
    s = stage_id[4:] if stage_id.startswith("mem_") else stage_id
    if s.endswith("_1"):
        s = s[:-2]
    return s.lower()


def ratio(a, b):
    if not a or not b:
        return 0.0
    return difflib.SequenceMatcher(None, a, b).ratio()


def match_operator(cn, en, stages):
    cn_st = cn_sc = None
    for st in stages:
        sc = ratio(cn or "", st.cat_three)
        if cn_sc is None or sc > cn_sc:
            cn_sc, cn_st = sc, st
    en_st = en_sc = None
    for st in stages:
        sc = ratio((en or "").lower(), code_of(st.stage_id))
        if en_sc is None or sc > en_sc:
            en_sc, en_st = sc, st
    if en_sc is not None and en_sc >= 0.85:
        return {"operator": en_st.cat_three, "stage_id": en_st.stage_id, "score": round(en_sc, 3), "by": "en"}
    if cn_sc is not None and cn_sc >= 0.4:
        return {"operator": cn_st.cat_three, "stage_id": cn_st.stage_id, "score": round(cn_sc, 3), "by": "cn"}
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


def wait_detail_png(d, png, tries=16, delay=0.7):
    for _ in range(tries):
        d.screencap(png)
        size = os.path.getsize(png) if os.path.exists(png) else 0
        if size < 800000:
            time.sleep(delay)
            continue
        if not status_tokens(run_ocr(png)):
            return True
        time.sleep(delay)
    return False


def back_to_grid(d, png, sc):
    for _ in range(4):
        d.tap(*sc.pt(*BACK_XY))
        time.sleep(1.2)
        if grid_cells(d, png):
            return True
    d.tap(*sc.pt(*HOME_XY))
    time.sleep(1.5)
    tab = find_tab(d)
    if tab:
        d.tap(*tab)
        time.sleep(1.3)
    return bool(grid_cells(d, png))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--adb", default=r"D:\Program Files\Netease\MuMu\nx_main\adb.exe")
    ap.add_argument("--serial", default="127.0.0.1:16384")
    ap.add_argument("--max", type=int, default=8)
    args = ap.parse_args()
    d = AdbDriver(args.adb, args.serial)
    _sz = os.path.join(STATE, "_sz.png")
    d.screencap(_sz)
    sc = Scale.from_png(_sz)

    cat = load_catalog()
    stages = [s for s in cat.stages if s.is_paradox]

    gp = os.path.join(STATE, "_stream_grid.png")
    cells = grid_cells(d, gp)
    if not any(c["status"] == "未通过" for c in cells):
        tab = find_tab(d)
        if tab:
            d.tap(*tab)
            time.sleep(1.3)
            cells = grid_cells(d, gp)

    attempted = set()
    records = []
    for _ in range(args.max):
        failed = [c for c in cells if c["status"] == "未通过" and (c["row"], c["col"]) not in attempted]
        if not failed:
            break
        c = failed[0]
        attempted.add((c["row"], c["col"]))
        y = sc.y(ROW_TAP_Y.get(c["row"], 330))
        d.tap(c["x"], y)
        det = os.path.join(STATE, "_stream_det.png")
        ok = wait_detail_png(d, det)
        cn = en = None
        match = None
        copilot = None
        err = None
        if ok:
            cn, en = crop_names(det)
            match = match_operator(cn, en, stages)
            if match:
                try:
                    copilot = first_matching_copilot_id(match["stage_id"])
                except PrtsError as e:
                    err = str(e)
        records.append({"row": c["row"], "col": c["col"], "tap": [c["x"], y],
                        "ocr_cn": cn, "ocr_en": en, "match": match,
                        "operator": match["operator"] if match else None,
                        "stage_id": match["stage_id"] if match else None,
                        "copilot_id": copilot, "error": err})
        back_to_grid(d, os.path.join(STATE, "_stream_back.png"), sc)
        cells = grid_cells(d, gp)

    with open(os.path.join(STATE, "_stream_result.json"), "w", encoding="utf-8") as f:
        json.dump({"records": records}, f, ensure_ascii=False, indent=2)
    print("DONE records=", len(records))


if __name__ == "__main__":
    main()
