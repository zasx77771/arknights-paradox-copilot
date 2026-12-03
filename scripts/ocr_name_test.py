"""名字识别补强测试：裁剪详情页左下大号名字区、放大 2x 再 OCR。"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
from PIL import Image  # noqa: E402
import numpy as np  # noqa: E402
from rapidocr_onnxruntime import RapidOCR  # noqa: E402

engine = RapidOCR()
STATE = os.path.join(ROOT, "state")


def box_h(box):
    return max(p[1] for p in box) - min(p[1] for p in box)


def big_cjk(res):
    best = None
    bh = 0
    for box, text, score in res or []:
        t = (text or "").strip()
        if not t:
            continue
        if any("\u4e00" <= c <= "\u9fff" for c in t):
            h = box_h(box)
            if h > bh:
                bh = h
                best = t
    return best


def analyze(path):
    img = Image.open(path).convert("RGB")
    W, H = img.size
    crop = img.crop((0, int(H * 0.58), int(W * 0.65), H))
    crop = crop.resize((crop.width * 2, crop.height * 2), Image.LANCZOS)
    arr = np.array(crop)[:, :, ::-1]
    res, _ = engine(arr)
    texts = [(t.strip(), round(box_h(b))) for b, t, s in (res or []) if (t or "").strip()]
    return {"crop_big": big_cjk(res), "texts": texts}


def main():
    out = {}
    for f in sys.argv[1:]:
        p = f if os.path.isabs(f) else os.path.join(ROOT, f)
        if not os.path.exists(p):
            out[os.path.basename(p)] = {"error": "missing"}
            continue
        out[os.path.basename(p)] = analyze(p)
    with open(os.path.join(STATE, "_nametest.json"), "w", encoding="utf-8") as fp:
        json.dump(out, fp, ensure_ascii=False, indent=2)
    print("done", list(out.keys()))


if __name__ == "__main__":
    main()
