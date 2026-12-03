"""诊断2：强制 user_dir 到 state/maa_user 以捕获 MaaCore 日志，打印版本与 connect 结果。"""
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from arktools.config import load_config  # noqa: E402
from asst.asst import Asst  # noqa: E402

cfg = load_config()
udir = os.path.join(ROOT, "state", "maa_user")
os.makedirs(udir, exist_ok=True)
print("user_dir:", udir)

ok = Asst.load(path=cfg.maa_root, user_dir=udir)
print("Asst.load:", ok)
print("libpath:", getattr(Asst, "_Asst__libpath", None))

cb = Asst.CallBackType(lambda msg, details, arg: None)
a = Asst(callback=cb)
try:
    print("version:", a.get_version())
except Exception as e:  # noqa: BLE001
    print("version err:", repr(e))

print("is_running:", end=" ")
try:
    print(a.running())
except Exception as e:  # noqa: BLE001
    print("running err:", repr(e))

for conf in ("MuMuEmulator12", "General"):
    try:
        print(f"connect[{conf}] ->", a.connect(cfg.adb_path, cfg.address, conf))
    except Exception as e:  # noqa: BLE001
        print(f"connect[{conf}] EXC:", repr(e))

time.sleep(1)
print("=== files under user_dir ===")
for base, _dirs, files in os.walk(udir):
    for f in files:
        p = os.path.join(base, f)
        print(p, os.path.getsize(p))
