"""Task 6 悖论计划纯函数测试：顺序命中、已完成跳过、无悖论跳过、缺作业跳过。"""
import unittest

from arktools.domain.models import Stage, Operator
from arktools.prts.level_catalog import LevelCatalog
from arktools.domain.paradox_plan import plan_paradox


def cat():
    return LevelCatalog(
        [Stage("obt/x", "mem_demkni_1", "悖论模拟", "重装", "塞雷娅", "死路")]
    )


class TestPlan(unittest.TestCase):
    def test_basic(self):
        plan, skipped = plan_paradox(
            [Operator("塞雷娅", True)],
            cat(),
            lambda sid: (111335, "a.json") if sid == "mem_demkni_1" else None,
            set(),
        )
        self.assertEqual(len(plan), 1)
        self.assertEqual(plan[0].copilot_id, 111335)
        self.assertEqual(plan[0].stage_id, "mem_demkni_1")
        self.assertEqual(plan[0].operator_name, "塞雷娅")
        self.assertEqual(plan[0].filename, "a.json")
        self.assertEqual(skipped, [])

    def test_skip_completed(self):
        plan, skipped = plan_paradox(
            [Operator("塞雷娅", True)],
            cat(),
            lambda sid: (1, "a.json"),
            {"mem_demkni_1"},
        )
        self.assertEqual(plan, [])
        self.assertEqual(skipped[0]["reason"], "已完成")

    def test_skip_no_paradox(self):
        plan, skipped = plan_paradox(
            [Operator("阿米娅", True)], cat(), lambda s: None, set()
        )
        self.assertEqual(plan, [])
        self.assertEqual(skipped[0]["reason"], "无悖论模拟")

    def test_skip_missing_copilot(self):
        plan, skipped = plan_paradox(
            [Operator("塞雷娅", True)], cat(), lambda s: None, set()
        )
        self.assertEqual(plan, [])
        self.assertEqual(skipped[0]["reason"], "缺作业")

    def test_not_owned_is_ignored_entirely(self):
        plan, skipped = plan_paradox(
            [Operator("塞雷娅", False)], cat(), lambda s: (1, "a.json"), set()
        )
        self.assertEqual(plan, [])
        self.assertEqual(skipped, [])

    def test_order_preserved(self):
        catalog = LevelCatalog(
            [
                Stage("obt/a", "mem_a_1", "悖论模拟", "近卫", "甲", "A"),
                Stage("obt/b", "mem_b_1", "悖论模拟", "近卫", "乙", "B"),
            ]
        )
        plan, _ = plan_paradox(
            [Operator("乙"), Operator("甲")],
            catalog,
            lambda sid: (1, f"{sid}.json"),
            set(),
        )
        self.assertEqual([p.operator_name for p in plan], ["乙", "甲"])
        self.assertEqual([p.stage_id for p in plan], ["mem_b_1", "mem_a_1"])


if __name__ == "__main__":
    unittest.main()
