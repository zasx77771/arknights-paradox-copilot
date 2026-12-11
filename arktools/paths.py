"""程序基准目录解析（纯逻辑，可离线单测）。

打包成 PyInstaller exe 后 ``__file__`` / ``__package__`` 不可靠，必须用
``sys.executable`` 的目录作为程序目录；源码运行时则用仓库根。
"""
from __future__ import annotations

import os


def resolve_base_dir(frozen: bool, executable: str, package_file: str) -> str:
    """返回程序基准目录。

    - ``frozen=True``（打包后）：返回 ``os.path.dirname(executable)``
    - ``frozen=False``（源码运行）：返回 arktools 包所在仓库根，即
      ``dirname(dirname(package_file))``
    """
    if frozen:
        return os.path.dirname(executable)
    return os.path.dirname(os.path.dirname(package_file))


def app_base_dir() -> str:
    """当前进程的程序基准目录（自动区分打包/源码）。"""
    import sys

    return resolve_base_dir(getattr(sys, "frozen", False), sys.executable, __file__)
