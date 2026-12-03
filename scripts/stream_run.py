"""A2 流式全自动：点一个做一个。

对每个 ○未通过 卡片：点卡→读全名→配对作业→点开始模拟→按 skill 序号选技能→
MAA ParadoxCopilot 打这一场→回退网格→重读本屏→下一个。
用法：python scripts/stream_run.py --max 1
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

from arktools.config import load_config  # noqa: E402
from arktools.paradox.adb import AdbDriver  # noqa: E402
from arktools.paradox.geometry import Scale  # noqa: E402
from arktools.paradox.ocrgrid import run_ocr, analyze_status_grid  # noqa: E402
from arktools.prts.level_catalog import load_catalog  # noqa: E402
from arktools.prts.copilot_repo import first_matching_copilot_id, get_copilot  # noqa: E402
from arktools.maa.runner import MaaRunner  # noqa: E402

ENGINE = RapidOCR()
STATE = os.path.join(ROOT, "state")
ROW_TAP_Y = {0: 330, 1: 800}
BACK_XY = (60, 55)
HOME_XY = (320, 55)
SKILL_ROW_Y = {1: 170, 2: 510, 3: 850}  # 技能弹窗里第 i 个技能的大致 y（x=620）
ALIAS_STAGE = {"degenbrecher": "mem_blkkgt_1"}  # 英文名→关卡（英文≠内部代号时兜底，如 锏）


def box_h(box):
    return max(p[1] for p in box) - min(p[1] for p in box)


def status_tokens(res):
    return [t for _b, t, _s in (res or []) if (t or "").strip() in ("已通过", "未通过")]


def crop_names(png):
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
                cnh, cn = h, t
        elif len(t) >= 3 and all((("a" <= ch.lower() <= "z") or ch in " '-.") for ch in t):
            if h > enh:
                enh, en = h, t
    return cn, en


def code_of(sid):
    s = sid[4:] if sid.startswith("mem_") else sid
    if s.endswith("_1"):
        s = s[:-2]
    return s.lower()


def ratio(a, b):
    return difflib.SequenceMatcher(None, a or "", b or "").ratio()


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
        return en_st
    if cn_sc is not None and cn_sc >= 0.4:
        return cn_st
    return None


def find_text(res, substr, min_x=None, min_y=None):
    for box, text, score in res or []:
        t = (text or "").strip()
        if substr in t:
            cx = sum(q[0] for q in box) / 4
            cy = sum(q[1] for q in box) / 4
            if min_x is not None and cx < min_x:
                continue
            if min_y is not None and cy < min_y:
                continue
            return int(cx), int(cy)
    return None


def settlement_ok(d, png):
    """看结算后界面左下角：已完成→True；未完成/可开始模拟→False；判断不了→None。"""
    d.screencap(png)
    img = Image.open(png).convert("RGB")
    W, H = img.size
    crop = img.crop((0, int(H * 0.80), int(W * 0.55), H))
    crop = crop.resize((crop.width * 2, crop.height * 2), Image.LANCZOS)
    arr = np.array(crop)[:, :, ::-1]
    res, _ = ENGINE(arr)
    text = "".join((t or "") for _b, t, _s in (res or []))
    if "已完成" in text:
        return True
    if "未完成" in text or "可开始模拟" in text:
        return False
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


def wait_screen(d, png, want="detail", tries=18, delay=0.7):
    """等详情页真正加载：必须出现“开始模拟”文字，且不含未通过状态（压暗网格帧会被排除）。"""
    for _ in range(tries):
        d.screencap(png)
        size = os.path.getsize(png) if os.path.exists(png) else 0
        if size < 800000:
            time.sleep(delay)
            continue
        res = run_ocr(png)
        texts = [(t or "") for _b, t, _s in res]
        if any("开始模拟" in t for t in texts) and not status_tokens(res):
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
    ap.add_argument("--max", type=int, default=1)
    ap.add_argument("--run-timeout", type=float, default=600.0)
    args = ap.parse_args()

    cfg = load_config()
    cat = load_catalog()
    stages = [s for s in cat.stages if s.is_paradox]
    d = AdbDriver(args.adb, args.serial)
    _sz = os.path.join(STATE, "_sz.png")
    d.screencap(_sz)
    sc = Scale.from_png(_sz)

    runner = MaaRunner(cfg.maa_root, cfg.adb_path, cfg.address, cfg.config_name, cfg.touch_mode,
                       run_timeout_sec=args.run_timeout)
    runner.load()
    if not runner.connect():
        print("CONNECT_FAILED")
        return

    gp = os.path.join(STATE, "_run_grid.png")
    cells = grid_cells(d, gp)
    if not cells:  # 不在网格（可能在详情/别处）→ 退回网格
        back_to_grid(d, gp, sc)
        cells = grid_cells(d, gp)
    if cells and not any(c["status"] == "未通过" for c in cells):  # 整屏已通过→逆序
        tab = find_tab(d)
        if tab:
            d.tap(*tab)
            time.sleep(1.3)
            cells = grid_cells(d, gp)

    skip = set()
    records = []
    for _ in range(args.max):
        failed = [c for c in cells if c["status"] == "未通过" and (c["row"], c["col"]) not in skip]
        if not failed:
            break
        c = failed[0]
        y = sc.y(ROW_TAP_Y.get(c["row"], 330))
        rec = {"row": c["row"], "col": c["col"]}
        # 点卡进详情
        d.tap(c["x"], y)
        det = os.path.join(STATE, "_run_det.png")
        if not wait_screen(d, det, "detail"):
            rec["error"] = "detail_not_loaded"
            records.append(rec)
            skip.add((c["row"], c["col"]))
            back_to_grid(d, os.path.join(STATE, "_run_back.png"), sc)
            cells = grid_cells(d, gp)
            continue
        res = run_ocr(det)
        cn, en = crop_names(det)
        st = match_operator(cn, en, stages)
        if st is None:
            en_key = (en or "").lower().replace(" ", "").replace(".", "").replace("'", "")
            if en_key in ALIAS_STAGE:
                st = cat.find(ALIAS_STAGE[en_key])
        rec.update({"ocr_cn": cn, "ocr_en": en, "operator": st.cat_three if st else None,
                    "stage_id": st.stage_id if st else None})
        if not st:
            rec["error"] = "unmatched_operator"
            records.append(rec)
            skip.add((c["row"], c["col"]))
            back_to_grid(d, os.path.join(STATE, "_run_back.png"), sc)
            cells = grid_cells(d, gp)
            continue
        cid = first_matching_copilot_id(st.stage_id)
        if not cid:
            rec["error"] = "no_copilot"
            records.append(rec)
            skip.add((c["row"], c["col"]))
            back_to_grid(d, os.path.join(STATE, "_run_back.png"), sc)
            cells = grid_cells(d, gp)
            continue
        obj = get_copilot(cid)
        cache = os.path.join(ROOT, cfg.cache_dir)
        os.makedirs(cache, exist_ok=True)
        path = os.path.abspath(os.path.join(cache, f"{cid}.json"))
        with open(path, "w", encoding="utf-8") as f:
            json.dump(obj, f, ensure_ascii=False, indent=2)
        # 找该干员在作业里的技能序号
        skill = 1
        for op in obj.get("opers", []):
            if op.get("name") == st.cat_three:
                skill = int(op.get("skill", 1) or 1)
                break
        rec.update({"copilot_id": cid, "skill": skill})

        # 点详情页「开始模拟」→ 技能弹窗
        start = find_text(res, "开始模拟", min_x=sc.x(1100), min_y=sc.y(850))
        if not start:
            rec["error"] = "no_start_button"
            records.append(rec)
            skip.add((c["row"], c["col"]))
            back_to_grid(d, os.path.join(STATE, "_run_back.png"), sc)
            cells = grid_cells(d, gp)
            continue
        d.tap(*start)
        time.sleep(1.4)
        # 选技能
        d.tap(sc.x(620), sc.y(SKILL_ROW_Y.get(skill, 170)))
        time.sleep(0.9)
        # MAA 打
        post = os.path.join(STATE, "_run_post.png")
        try:
            runner.run_tasks([("ParadoxCopilot", {"filename": path})])
            rec["run"] = "done"
            time.sleep(1.0)
            rec["success"] = settlement_ok(d, post)
        except Exception as e:  # noqa: BLE001
            rec["run"] = "error"
            rec["error"] = str(e)
            rec["success"] = False
        if rec.get("success") is not True:
            skip.add((c["row"], c["col"]))
        back_to_grid(d, os.path.join(STATE, "_run_back.png"), sc)
        cells = grid_cells(d, gp)
        records.append(rec)

    with open(os.path.join(STATE, "_run_result.json"), "w", encoding="utf-8") as f:
        json.dump({"records": records}, f, ensure_ascii=False, indent=2)

    # 追加持久日志（每跑一个记一条，带时间戳，不覆盖历史）
    import datetime

    logdir = os.path.join(ROOT, "logs")
    os.makedirs(logdir, exist_ok=True)
    ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    jf = os.path.join(logdir, "paradox_runs.jsonl")
    lf = os.path.join(logdir, "paradox_runs.log")
    with open(jf, "a", encoding="utf-8") as jfh, open(lf, "a", encoding="utf-8") as lfh:
        for r in records:
            entry = {
                "time": ts,
                "operator": r.get("operator"),
                "stage_id": r.get("stage_id"),
                "copilot_id": r.get("copilot_id"),
                "skill": r.get("skill"),
                "success": r.get("success"),
                "error": r.get("error"),
            }
            jfh.write(json.dumps(entry, ensure_ascii=False) + "\n")
            if r.get("success") is True:
                status = "已完成 ✓"
            elif r.get("success") is False:
                status = "未完成 ✗"
            elif r.get("error"):
                status = "跳过(" + str(r.get("error")) + ")"
            else:
                status = "未完成"
            lfh.write(
                f"[{ts}] {r.get('operator') or '?'} | {r.get('stage_id') or '-'} | "
                f"作业{r.get('copilot_id') or '-'} | 技能{r.get('skill') or '-'} | {status}\n"
            )

    runner.close()
    print("DONE records=", len(records))


if __name__ == "__main__":
    main()
