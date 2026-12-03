"""OCR 可行性测试：对悖论列表截图跑 RapidOCR，打印每段文字的中心坐标/置信度/文本。"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
img = sys.argv[1] if len(sys.argv) > 1 else os.path.join(ROOT, "state", "_s4.png")

from rapidocr_onnxruntime import RapidOCR  # noqa: E402

engine = RapidOCR()
res, _elapse = engine(img)
if not res:
    print("NO_RESULT")
    sys.exit(0)
print(f"items={len(res)}")
rows = []
for box, text, score in res:
    cx = sum(p[0] for p in box) / 4.0
    cy = sum(p[1] for p in box) / 4.0
    rows.append((cy, cx, score, text))
for cy, cx, score, text in sorted(rows):
    print(f"cy={cy:6.0f} cx={cx:6.0f} s={score:.2f}  {text}")
