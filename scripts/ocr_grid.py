"""离线验证：对悖论列表截图，OCR 出每张卡的状态（已通过/未通过），按行分组写出 JSON。"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
from rapidocr_onnxruntime import RapidOCR  # noqa: E402

engine = RapidOCR()


def analyze(png):
    res, _ = engine(png)
    cells = []
    for box, text, score in res or []:
        t = (text or "").strip()
        if t in ("已通过", "未通过"):
            cx = sum(p[0] for p in box) / 4.0
            cy = sum(p[1] for p in box) / 4.0
            cells.append({"x": round(cx), "y": round(cy), "status": t, "score": round(score, 2)})
    # 按行分组（y 相近归一行）
    rows = {}
    for c in cells:
        key = None
        for k in rows:
            if abs(k - c["y"]) <= 40:
                key = k
                break
        if key is None:
            key = c["y"]
            rows[key] = []
        rows[key].append(c)
    lines = []
    for k in sorted(rows):
        r = sorted(rows[k], key=lambda z: z["x"])
        lines.append({"y": k, "statuses": [z["status"] for z in r], "xs": [z["x"] for z in r]})
    return {"png": os.path.basename(png), "total_status_cells": len(cells), "rows": lines}


def main():
    for name in sys.argv[1:]:
        p = name if os.path.isabs(name) else os.path.join(ROOT, name)
        out = analyze(p)
        jf = os.path.join(ROOT, "state", "_grid_" + os.path.basename(p).replace(".png", "") + ".json")
        with open(jf, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=2)
        print("WROTE", jf, "cells=", out["total_status_cells"])


if __name__ == "__main__":
    main()
