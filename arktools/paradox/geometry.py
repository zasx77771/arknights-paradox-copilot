"""按实际截图分辨率做坐标缩放（基准 1920×1080）。

脚本里写死的点击坐标都以 1920×1080 为基准；运行前截一张图取实际尺寸，
乘以 sx / sy 即得当前分辨率下的坐标。适合同比例 16:9 分辨率
（1280×720 / 1600×900 / 2560×1440 等），非 16:9 需另行适配。

注意：只缩放「写死的基准坐标」；OCR 返回的实际像素坐标与按 W/H 比例
裁剪的 crop 都不要缩放。
"""

BASE_W = 1920
BASE_H = 1080


class Scale:
    def __init__(self, w, h):
        self.w = int(w)
        self.h = int(h)
        self.sx = self.w / BASE_W
        self.sy = self.h / BASE_H

    def x(self, v):
        return int(round(v * self.sx))

    def y(self, v):
        return int(round(v * self.sy))

    def pt(self, x, y):
        return (self.x(x), self.y(y))

    @classmethod
    def from_png(cls, path):
        from PIL import Image

        with Image.open(path) as im:
            return cls(*im.size)
