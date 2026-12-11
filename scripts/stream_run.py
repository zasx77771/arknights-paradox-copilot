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

# 源码运行时需要把仓库根加入 sys.path 才能导入 arktools；打包（frozen）后由 PyInstaller 负责
if not getattr(sys, "frozen", False):
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from arktools.paths import app_base_dir  # noqa: E402
from arktools._version import __version__  # noqa: E402

ROOT = app_base_dir()

from arktools.config import load_config  # noqa: E402
from arktools.paradox.adb import AdbDriver  # noqa: E402
from arktools.paradox.geometry import Scale  # noqa: E402
from arktools.paradox.ocrgrid import run_ocr, analyze_status_grid  # noqa: E402
from arktools.paradox.nav import decide_nav_action, DANGER_MARKERS  # noqa: E402
from arktools.paradox.retry import count_attempt, order_failed  # noqa: E402
from arktools.paradox.skip_store import load_skip, save_skip, add_skip, remove_skip  # noqa: E402
from arktools.paradox.runlog import format_entry  # noqa: E402
from arktools.prts.level_catalog import load_catalog  # noqa: E402
from arktools.prts.copilot_repo import first_matching_copilot_id, get_copilot  # noqa: E402
from arktools.maa.runner import MaaRunner  # noqa: E402

ENGINE = RapidOCR()
STATE = os.path.join(ROOT, "state")
ROW_TAP_Y = {0: 330, 1: 800}
BACK_XY = (60, 55)
HOME_XY = (320, 55)
HOME_ICON_XY = (330, 55)  # 左上「小房子⌂」：从任意界面回主界面（安全兜底用）
MORE_XY = (1725, 57)  # 干员列表右上「⋯」，打开维度/排序面板
PANEL_CLOSE_XY = (1830, 45)  # 维度/排序面板右上「✕」关闭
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


def find_text_exact(res, target):
    """在 OCR 结果里找 strip 后逐字精确匹配 target 的文字框中心；找不到返回 None。

    与 find_text 的包含匹配区分，避免把「干员寻访」误当「干员」按钮。
    """
    for box, text, score in res or []:
        if (text or "").strip() == target:
            cx = sum(q[0] for q in box) / 4
            cy = sum(q[1] for q in box) / 4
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


def ensure_paradox_grid(d, sc, png, tries=15):
    """从任意页面（主界面 / 设置页 / 详情页 / 未知页）自动导航回「悖论模拟」列表。

    每轮先看当前是否已识别到网格；否则截图 OCR，用 decide_nav_action 决定下一步：
    点悖论 tab / 点主界面「干员」按钮 / 返回上一级 / 点小房子回主界面 / 安全取消危险弹窗。
    最多 tries 轮，最后返回网格 cells。

    安全约束（点击白名单）：本函数所有 d.tap 只会点 —— find_text_exact 命中的「干员」、
    find_text 命中的「悖论模拟」、HOME_ICON_XY（小房子）、MORE_XY（⋯，仅 open_more）、
    PANEL_CLOSE_XY（✕）、BACK_XY（返回），以及 cancel_danger 里命中的「取消」按钮。
    绝不点「采购中心 / 干员寻访 / 公开招募 / 寻访一次 / 寻访十次 / 确认支付 / 确认寻访 / 继续支付」。
    """
    cells = grid_cells(d, png)
    danger_rounds = 0  # 连续检测到支付/抽卡弹窗的轮数；非危险动作即清零
    for _ in range(tries):
        if cells:  # 已在网格 → 无需导航
            return cells
        d.screencap(png)
        res = run_ocr(png)
        texts = [t for _b, t, _s in res]
        action = decide_nav_action(texts, in_grid=bool(cells))
        if action != "cancel_danger":
            danger_rounds = 0  # 只要这一轮不是危险弹窗，连续计数就断开
        if action == "done":
            return cells
        if action == "tap_paradox":
            pt = find_text(res, "悖论模拟")
            if pt:
                # OCR 框坐标即截图原坐标（1920x1080），与 d.tap 一致，直接点
                d.tap(*pt)
                time.sleep(1.6)
        elif action == "tap_operator":
            pt = find_text_exact(res, "干员")
            if pt:
                d.tap(*pt)
                time.sleep(1.8)
        elif action == "open_more":
            # 干员列表顶部维度可换但看不到悖论：点右上「⋯」打开维度/排序面板
            d.tap(*sc.pt(*MORE_XY))
            time.sleep(1.4)
        elif action == "select_paradox_close":
            # 面板已开且含「悖论模拟」行：点该行切维度（面板仍开），再点「✕」关闭
            pt = find_text(res, "悖论模拟")
            if pt:
                # OCR 框坐标即截图原坐标（1920x1080），与 d.tap 一致，直接点
                d.tap(*pt)
                time.sleep(1.2)
            d.tap(*sc.pt(*PANEL_CLOSE_XY))
            time.sleep(1.2)
        elif action == "close_panel":
            # 面板已开但无悖论行：仅关闭面板
            d.tap(*sc.pt(*PANEL_CLOSE_XY))
            time.sleep(1.2)
        elif action == "go_home":
            # 误入采购中心 / 商店 / 招募 / 任意未知页 → 点左上「小房子⌂」回主界面，
            # 后续循环会重新判定（主界面 → tap_operator → 干员列表 → …）
            d.tap(*sc.pt(*HOME_ICON_XY))
            time.sleep(1.4)
        elif action == "cancel_danger":
            # 支付 / 抽卡确认弹窗：安全取消，绝不确认。连续 2 轮消不掉即中止。
            danger_rounds += 1
            if danger_rounds > 2:
                raise RuntimeError("检测到支付/抽卡弹窗，为安全已中止")
            # 1) 先发系统返回键，尝试关掉一层弹窗
            d.shell("input", "keyevent", "4")
            time.sleep(1.0)
            # 2) 重新截图确认；若仍有危险弹窗，只找「取消」按钮点，绝不点确认/继续/支付/寻访
            d.screencap(png)
            res2 = run_ocr(png)
            still_danger = any(
                any(m in (t or "") for m in DANGER_MARKERS)
                for _b, t, _s in (res2 or [])
            )
            if still_danger:
                pt = find_text(res2, "取消")
                if pt:
                    d.tap(*pt)
                    time.sleep(1.0)
        else:  # "back"：设置页 / 详情页 / 未知页 → 返回上一级
            d.tap(*sc.pt(*BACK_XY))
            time.sleep(1.2)
        cells = grid_cells(d, png)
    return grid_cells(d, png)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    ap.add_argument("--adb", default=r"D:\Program Files\Netease\MuMu\nx_main\adb.exe")
    ap.add_argument("--serial", default="127.0.0.1:16384")
    ap.add_argument("--max", type=int, default=1, help="-1 表示一直打到没有未通过为止")
    ap.add_argument("--run-timeout", type=float, default=600.0)
    ap.add_argument("--skip-file", default=os.path.join(ROOT, "state", "paradox_skip.json"),
                    help="持久化跳过名单路径（默认 state/paradox_skip.json）")
    ap.add_argument("--retry-skipped", action="store_true",
                    help="带上则包含名单内干员重试（不再预跳过名单）")
    args = ap.parse_args()

    cfg = load_config()
    # 加载关卡字典：网络异常重试 3 次，仍失败则清晰退出（不抛裸栈）
    cat = None
    for _i in range(3):
        try:
            cat = load_catalog()
            break
        except Exception as e:
            if _i == 2:
                print("加载关卡字典失败(网络)：", e)
                sys.exit(2)
            time.sleep(2)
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
    # 从任意页面（主界面 / 设置页 / 详情页等）自动导航回悖论列表，再取网格
    cells = ensure_paradox_grid(d, sc, gp)
    if cells and not any(c["status"] == "未通过" for c in cells):  # 整屏已通过→逆序
        tab = find_tab(d)
        if tab:
            d.tap(*tab)
            time.sleep(1.3)
            cells = grid_cells(d, gp)

    skip = set()
    skip_data = load_skip(args.skip_file)  # 持久化跳过名单（跨运行）
    # 默认：名单内的 stage_id 预跳过；--retry-skipped 时不预跳过（重新尝试）
    skip_ids = set() if args.retry_skipped else set(skip_data.keys())
    attempts = {}
    records = []
    processed = 0
    iterations = 0

    # 日志 / 结果路径与「每张卡即时落盘」写函数（替换原来跑完才写的整段）
    logdir = os.path.join(ROOT, "logs")
    os.makedirs(logdir, exist_ok=True)
    jf = os.path.join(logdir, "paradox_runs.jsonl")
    lf = os.path.join(logdir, "paradox_runs.log")
    result_path = os.path.join(STATE, "_run_result.json")

    def _record_once(rec):
        # 同一个 rec 对象只记一次（防外层兜底重复）
        if any(r is rec for r in records):
            return
        records.append(rec)
        entry, human = format_entry(rec)
        with open(jf, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
        with open(lf, "a", encoding="utf-8") as fh:
            fh.write(human + "\n")
        with open(result_path, "w", encoding="utf-8") as fh:
            json.dump({"records": records}, fh, ensure_ascii=False, indent=2)

    def _fail(stage_id, row, col, operator=None, persist=True):
        # 登记一次失败：stage_id 已知时按 stage_id 计次（跨位置严格重试），否则按 (row,col) 计次
        key = stage_id if stage_id else ("pos", row, col)
        if count_attempt(attempts, key):
            if stage_id:
                skip_ids.add(stage_id)
                if persist:
                    add_skip(skip_data, stage_id, operator)
                    save_skip(args.skip_file, skip_data)
            skip.add((row, col))

    while True:
        if args.max >= 0 and processed >= args.max:
            break
        iterations += 1
        if iterations > 1000:  # 安全上限，防止极端死循环
            break
        failed = order_failed(cells, skip)
        if not failed:
            break
        c = failed[0]
        processed += 1
        y = sc.y(ROW_TAP_Y.get(c["row"], 330))
        rec = {"row": c["row"], "col": c["col"]}
        # 外层兜底：点卡后到本轮结束的任何意外都不崩整轮，只记一条并回网格继续
        try:
            # 点卡进详情
            d.tap(c["x"], y)
            det = os.path.join(STATE, "_run_det.png")
            if not wait_screen(d, det, "detail"):
                rec["error"] = "detail_not_loaded"
                _record_once(rec)
                _fail(None, c["row"], c["col"])
                back_to_grid(d, os.path.join(STATE, "_run_back.png"), sc)
                cells = grid_cells(d, gp)
                if not cells:  # 快速返回失败（可能被弹窗/别处打断）→ 自动导航兜底
                    cells = ensure_paradox_grid(d, sc, gp)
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
                _record_once(rec)
                _fail(None, c["row"], c["col"])
                back_to_grid(d, os.path.join(STATE, "_run_back.png"), sc)
                cells = grid_cells(d, gp)
                if not cells:  # 快速返回失败（可能被弹窗/别处打断）→ 自动导航兜底
                    cells = ensure_paradox_grid(d, sc, gp)
                continue
            if st.stage_id in skip_ids:
                # 该干员此前已失败 2 次被放弃：不再开打，标记位置跳过
                rec["error"] = "skip_retry_exhausted"
                _record_once(rec)
                skip.add((c["row"], c["col"]))
                back_to_grid(d, os.path.join(STATE, "_run_back.png"), sc)
                cells = grid_cells(d, gp)
                if not cells:
                    cells = ensure_paradox_grid(d, sc, gp)
                processed -= 1  # 进详情读出在名单→退回、不开打，不计入 --max 次数
                continue
            # 查作业：单卡网络异常只跳过该卡，不崩整轮，也不误记永久跳过
            try:
                cid = first_matching_copilot_id(st.stage_id)
            except Exception as e:
                rec["error"] = "network:" + str(e)[:160]
                _record_once(rec)
                _fail(st.stage_id, c["row"], c["col"], st.cat_three, persist=False)
                back_to_grid(d, os.path.join(STATE, "_run_back.png"), sc)
                cells = grid_cells(d, gp)
                if not cells:
                    cells = ensure_paradox_grid(d, sc, gp)
                continue
            if not cid:
                rec["error"] = "no_copilot"
                _record_once(rec)
                _fail(st.stage_id, c["row"], c["col"], st.cat_three)
                back_to_grid(d, os.path.join(STATE, "_run_back.png"), sc)
                cells = grid_cells(d, gp)
                if not cells:  # 快速返回失败（可能被弹窗/别处打断）→ 自动导航兜底
                    cells = ensure_paradox_grid(d, sc, gp)
                continue
            # 取作业详情：同样单卡网络异常不崩整轮
            try:
                obj = get_copilot(cid)
            except Exception as e:
                rec["error"] = "network:" + str(e)[:160]
                _record_once(rec)
                _fail(st.stage_id, c["row"], c["col"], st.cat_three, persist=False)
                back_to_grid(d, os.path.join(STATE, "_run_back.png"), sc)
                cells = grid_cells(d, gp)
                if not cells:
                    cells = ensure_paradox_grid(d, sc, gp)
                continue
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
                _record_once(rec)
                _fail(st.stage_id, c["row"], c["col"], st.cat_three)
                back_to_grid(d, os.path.join(STATE, "_run_back.png"), sc)
                cells = grid_cells(d, gp)
                if not cells:  # 快速返回失败（可能被弹窗/别处打断）→ 自动导航兜底
                    cells = ensure_paradox_grid(d, sc, gp)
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
                _fail(st.stage_id, c["row"], c["col"], st.cat_three)
            if rec.get("success") is True and st and st.stage_id in skip_data:
                # 本次通过 → 从持久名单移除
                remove_skip(skip_data, st.stage_id)
                save_skip(args.skip_file, skip_data)
            back_to_grid(d, os.path.join(STATE, "_run_back.png"), sc)
            cells = grid_cells(d, gp)
            if not cells:  # 快速返回失败（可能被弹窗/别处打断）→ 自动导航兜底
                cells = ensure_paradox_grid(d, sc, gp)
            _record_once(rec)
        except Exception as e:
            rec["error"] = "unexpected:" + str(e)[:160]
            _record_once(rec)
            try:
                back_to_grid(d, os.path.join(STATE, "_run_back.png"), sc)
            except Exception:
                pass
            cells = grid_cells(d, gp)
            continue

    runner.close()
    print("DONE records=", len(records))


if __name__ == "__main__":
    main()
