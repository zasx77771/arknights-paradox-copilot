"""名字匹配补强测试：中文模糊 + 英文代号 双信号，对关卡字典里悖论干员做最优匹配。"""
import json
import os
import sys
import difflib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from arktools.prts.level_catalog import load_catalog  # noqa: E402


def code_of(stage_id):
    s = stage_id
    if s.startswith("mem_"):
        s = s[4:]
    if s.endswith("_1"):
        s = s[:-2]
    return s.lower()


def ratio(a, b):
    if not a or not b:
        return 0.0
    return difflib.SequenceMatcher(None, a, b).ratio()


def best_match(cn, en, stages):
    best = None
    best_score = 0.0
    for st in stages:
        sc_cn = ratio(cn, st.cat_three)
        sc_en = ratio((en or "").lower(), code_of(st.stage_id))
        sc = max(sc_cn, sc_en)
        if sc > best_score:
            best_score = sc
            best = {"operator": st.cat_three, "stage_id": st.stage_id,
                    "code": code_of(st.stage_id), "score": round(sc, 3),
                    "sc_cn": round(sc_cn, 3), "sc_en": round(sc_en, 3)}
    return best


def main():
    cat = load_catalog()
    stages = [s for s in cat.stages if s.is_paradox]
    samples = [
        {"cn": "铜", "en": "Degenbrecher"},
        {"cn": "优白", "en": "Qiubai"},
        {"cn": "泰", "en": "Shu"},
        {"cn": "余", "en": "Yu"},
        {"cn": "泥岩", "en": "Mudrock"},
        {"cn": "尿罪", "en": "Penance"},
        {"cn": "百炼嘉维尔", "en": "Gavial the Invincible"},
    ]
    out = []
    for s in samples:
        out.append({"sample": s, "match": best_match(s["cn"], s["en"], stages)})
    with open(os.path.join(ROOT, "state", "_matchtest.json"), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print("done samples=", len(out), "paradox_stages=", len(stages))


if __name__ == "__main__":
    main()
