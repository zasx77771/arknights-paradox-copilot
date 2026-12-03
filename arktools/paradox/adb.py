"""ADB 设备控制封装（最小可用）。

仅封装本工具需要的四个动作：shell / tap / swipe / screencap。
使用 subprocess.run 调 ``adb -s <serial> ...``，带简单超时；不做连接管理。
真实设备操作只在用户机器上运行，离线单测不会实例化它去连设备。
"""
from __future__ import annotations

import subprocess


class AdbDriver:
    """对单个 adb serial 的薄封装。"""

    def __init__(self, adb_path, serial="127.0.0.1:16384", timeout=30):
        self.adb_path = str(adb_path)
        self.serial = str(serial)
        self.timeout = int(timeout)

    def _base(self):
        return [self.adb_path, "-s", self.serial]

    def _run(self, args, binary=False, timeout=None):
        cmd = self._base() + [str(a) for a in args]
        proc = subprocess.run(
            cmd,
            capture_output=True,
            timeout=timeout or self.timeout,
        )
        if proc.returncode != 0:
            err = proc.stderr.decode("utf-8", "replace") if not binary else repr(proc.stderr[:300])
            raise RuntimeError(
                f"adb 命令失败 (exit={proc.returncode}): {' '.join(cmd)} :: {err.strip()}"
            )
        return proc.stdout if binary else proc.stdout.decode("utf-8", "replace")

    def shell(self, *args) -> str:
        """执行 ``adb shell <args...>``，返回 stdout 文本。"""
        return self._run(["shell", *args])

    def tap(self, x, y) -> str:
        """点击屏幕坐标 (x, y)。"""
        return self.shell("input", "tap", int(x), int(y))

    def swipe(self, x1, y1, x2, y2, duration_ms=500) -> str:
        """从 (x1,y1) 滑到 (x2,y2)，duration_ms 为滑动时长。"""
        return self.shell(
            "input", "swipe", int(x1), int(y1), int(x2), int(y2), int(duration_ms)
        )

    def screencap(self, path) -> str:
        """截图并保存到本地 path。

        用 ``exec-out screencap -p`` 取原始 PNG 字节，避免 shell 文本管道对
        CRLF 的破坏；写入本地二进制文件后返回 path。
        """
        data = self._run(
            ["exec-out", "screencap", "-p"],
            binary=True,
            timeout=max(self.timeout, 60),
        )
        with open(path, "wb") as f:
            f.write(data)
        return str(path)
