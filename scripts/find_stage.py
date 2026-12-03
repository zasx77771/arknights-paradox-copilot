"""查 锏 / degenbrecher 的悖论关卡 stage_id。"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
from arktools.prts.level_catalog import load_catalog  # noqa: E402

cat = load_catalog()
hits = []
for s in cat.stages:
    if s.is_paradox and ("锏" in (s.cat_three or "") or "degen" in s.stage_id.lower() or "dgen" in s.stage_id.lower()):
        hits.append((s.cat_three, s.stage_id, s.name))
for h in hits:
    print(h)
print("total paradox:", sum(1 for s in cat.stages if s.is_paradox))
