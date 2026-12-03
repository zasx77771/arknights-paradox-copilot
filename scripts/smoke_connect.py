"""只做连接冒烟：加载 MaaCore 并连接 MuMu，不做任何游戏操作。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from arktools.config import load_config  # noqa: E402
from arktools.maa.runner import MaaRunner  # noqa: E402


def main() -> int:
    cfg = load_config()
    print("maa_root:", cfg.maa_root)
    print("adb_path:", cfg.adb_path)
    print("address:", cfg.address)
    r = MaaRunner(cfg.maa_root, cfg.adb_path, cfg.address, cfg.config_name, cfg.touch_mode)
    r.load()
    try:
        ok = r.connect()
        print("CONNECTED:", ok)
        return 0 if ok else 2
    finally:
        try:
            r.close()
        except Exception as e:  # noqa: BLE001
            print("close err:", e)


if __name__ == "__main__":
    sys.exit(main())
