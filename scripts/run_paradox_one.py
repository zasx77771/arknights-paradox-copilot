"""A2 验证：用 MaaCore 的 ParadoxCopilot 任务跑单个干员悖论。

用法：python scripts/run_paradox_one.py <copilot_id> [timeout_sec]
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from arktools.config import load_config  # noqa: E402
from arktools.prts.copilot_repo import get_copilot  # noqa: E402
from arktools.maa.runner import MaaRunner  # noqa: E402


def main():
    cid = int(sys.argv[1])
    timeout = float(sys.argv[2]) if len(sys.argv) > 2 else 300.0

    cfg = load_config()
    obj = get_copilot(cid)
    cache = os.path.join(ROOT, cfg.cache_dir)
    os.makedirs(cache, exist_ok=True)
    path = os.path.abspath(os.path.join(cache, f"{cid}.json"))
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)
    print("copilot saved:", path, "stage:", obj.get("stage_name"))

    r = MaaRunner(cfg.maa_root, cfg.adb_path, cfg.address, cfg.config_name, cfg.touch_mode, run_timeout_sec=timeout)
    r.load()
    print("connect:", r.connect())
    try:
        r.run_tasks([("ParadoxCopilot", {"filename": path})])
        print("run_tasks returned")
    except Exception as e:  # noqa: BLE001
        print("run_tasks EXC:", repr(e))
    finally:
        print("messages:", len(r.messages))
        for m in r.messages[-12:]:
            print("  ", m.get("what"))
        r.close()


if __name__ == "__main__":
    main()
