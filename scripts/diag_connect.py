"""诊断连接：加载 MaaCore，分别用两种 config 连接，打印结果与日志时间戳。"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from arktools.config import load_config  # noqa: E402

cfg = load_config()
log = os.path.join(cfg.maa_root, "debug", "asst.log")
print("log exists:", os.path.exists(log))
print("log mtime before:", os.path.getmtime(log) if os.path.exists(log) else None, "size:", os.path.getsize(log) if os.path.exists(log) else None)

from asst.asst import Asst  # noqa: E402

ok = Asst.load(path=cfg.maa_root)
print("Asst.load:", ok)
try:
    print("version:", Asst.get_version())
except Exception as e:  # noqa: BLE001
    print("version err:", e)

cb = Asst.CallBackType(lambda msg, details, arg: None)
a = Asst(callback=cb)
for conf in ("MuMuEmulator12", "General"):
    try:
        r = a.connect(cfg.adb_path, cfg.address, conf)
        print(f"connect[{conf}] ->", r)
    except Exception as e:  # noqa: BLE001
        print(f"connect[{conf}] EXC:", repr(e))
try:
    a.stop()
except Exception:
    pass

print("log mtime after:", os.path.getmtime(log) if os.path.exists(log) else None, "size:", os.path.getsize(log) if os.path.exists(log) else None)
