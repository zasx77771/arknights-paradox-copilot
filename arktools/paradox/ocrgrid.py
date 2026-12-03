"""悖论模拟界面的纯 OCR 解析。

包含三件事，全部只读、不触达设备：
- run_ocr：对一张截图跑 RapidOCR，返回 [(box, text, score), ...]；
- analyze_status_grid：从 OCR 结果中提取「已通过 / 未通过」状态文字，按行分组、
  行内按 x 升序，输出带 row/col 的卡片状态列表；
- extract_big_name：从详情页 OCR 结果中挑出左下角的大号中文干员名。

坐标约定（1920x1080 截图，已离线验证）：
- 状态文字中心 x ≈ [133,372,612,851,1090,1330,1570,1809]，行 y ≈ 546（上排）、1025（下排）；
- 卡片主体中心 y：上排 ≈320，下排 ≈800（见 scan_paradox）。
"""
from __future__ import annotations

import re
from typing import List, Optional, Tuple

# OCR 原始项类型：box 为四点多边形 [[x,y], ...]，text 为识别文本，score 为置信度
Box = List[List[float]]
OcrItem = Tuple[Box, str, float]

STATUS_PASS = "已通过"
STATUS_FAIL = "未通过"

# 同一行的 y 允许偏差（像素）
_ROW_Y_TOL = 40

# 大号干员名位于画面左侧偏下
_NAME_MAX_X = 900
_NAME_MIN_Y = 600

_CJK_RE = re.compile(r"[\u4e00-\u9fff]")

_engine = None


def _get_engine():
    """懒加载 RapidOCR 单例（首次初始化较慢）。"""
    global _engine
    if _engine is None:
        from rapidocr_onnxruntime import RapidOCR

        _engine = RapidOCR()
    return _engine


def _load_bgr(png_path):
    """用 PIL 读图并转成 BGR ndarray。

    直接把路径交给 RapidOCR 在中文路径下不可靠，且不同解码方式会影响字形识别；
    统一经 PIL 解码后再传 ndarray，既规避中文路径问题，识别结果也更稳定。
    """
    import numpy as np
    from PIL import Image

    rgb = np.array(Image.open(png_path).convert("RGB"))
    return rgb[:, :, ::-1].copy()


def run_ocr(png_path) -> List[OcrItem]:
    """对 png_path 跑 RapidOCR，返回 [(box, text, score), ...]。"""
    engine = _get_engine()
    result, _elapse = engine(_load_bgr(png_path))
    items: List[OcrItem] = []
    for box, text, score in result or []:
        items.append((box, text, float(score)))
    return items


def _center(box) -> Tuple[float, float]:
    """四点多边形中心坐标。"""
    xs = [float(p[0]) for p in box]
    ys = [float(p[1]) for p in box]
    return sum(xs) / len(xs), sum(ys) / len(ys)


def analyze_status_grid(ocr_result: List[OcrItem]) -> List[dict]:
    """从 OCR 结果提取状态网格。

    仅保留文本为「已通过 / 未通过」的项；按 y 相近（±40）聚成行，
    行自上而下编号，行内按 x 升序编号。返回：
        [{"row": i, "col": j, "x": cx, "y": cy, "status": "已通过|未通过"}, ...]
    """
    cells = []
    for box, text, _score in ocr_result:
        t = (text or "").strip()
        if t not in (STATUS_PASS, STATUS_FAIL):
            continue
        cx, cy = _center(box)
        cells.append({"cx": cx, "cy": cy, "status": t})

    if not cells:
        return []

    # 按 y 升序，逐项归入「均值邻近」的行
    cells.sort(key=lambda c: c["cy"])
    rows: List[dict] = []
    for c in cells:
        if rows and abs(c["cy"] - rows[-1]["mean"]) <= _ROW_Y_TOL:
            row = rows[-1]
            row["cells"].append(c)
            row["mean"] = sum(x["cy"] for x in row["cells"]) / len(row["cells"])
        else:
            rows.append({"mean": c["cy"], "cells": [c]})

    rows.sort(key=lambda r: r["mean"])

    out: List[dict] = []
    for i, row in enumerate(rows):
        row["cells"].sort(key=lambda c: c["cx"])
        for j, c in enumerate(row["cells"]):
            out.append(
                {
                    "row": i,
                    "col": j,
                    "x": round(c["cx"]),
                    "y": round(c["cy"]),
                    "status": c["status"],
                }
            )
    return out


def extract_big_name(ocr_result: List[OcrItem]) -> Optional[str]:
    """从详情页 OCR 结果中提取左下角的大号干员中文名。

    策略：在「左下方区域」（cx < 900 且 cy > 600）内，挑取框高度最大且包含中文
    的文本，返回其内容；找不到返回 None。

    说明：任务原描述为「不是纯英文字母/数字」，这里收紧为「必须含中文」——
    干员名在本页一律为中文，且英文名（如 Ch'entheiHolungday）高度远小于中文名，
    收紧后既能排除英文名/数字，又能避开标点导致的误判。
    """
    candidates = []
    for box, text, _score in ocr_result:
        t = (text or "").strip()
        if not t or not _CJK_RE.search(t):
            continue
        cx, cy = _center(box)
        if cx >= _NAME_MAX_X or cy <= _NAME_MIN_Y:
            continue
        ys = [float(p[1]) for p in box]
        height = max(ys) - min(ys)
        candidates.append((height, t))

    if not candidates:
        return None

    candidates.sort(key=lambda z: z[0], reverse=True)
    return candidates[0][1]
