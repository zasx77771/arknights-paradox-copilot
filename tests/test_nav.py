"""从任意页面导航回「悖论模拟」列表的纯逻辑单测。

decide_nav_action 只做文本判定，不触达设备/OCR/adb，可完全离线运行。
"""
import unittest

from arktools.paradox.nav import decide_nav_action


class TestDecideNavAction(unittest.TestCase):
    def test_in_grid_done(self):
        # 已识别到网格 → 无需导航
        self.assertEqual(decide_nav_action(["已通过", "未通过"], True), "done")

    def test_paradox_tab(self):
        # 出现「悖论模拟」筛选维度 tab → 点它激活维度
        self.assertEqual(decide_nav_action(["等级", "稀有度", "悖论模拟"], False), "tap_paradox")

    def test_main_operator_button(self):
        # 主界面有「干员」按钮 → 点进干员列表
        self.assertEqual(decide_nav_action(["终端", "干员", "任务", "基建"], False), "tap_operator")

    def test_operator_recruit_not_operator(self):
        # 「干员寻访」不能被误当「干员」（必须精确匹配）；
        # 新规则第 9 条：非空但未命中任何页级特征 → go_home（误点未知页回头），而非 back
        got = decide_nav_action(["采购中心", "公开招募", "干员寻访"], False)
        self.assertNotEqual(got, "tap_operator")
        self.assertEqual(got, "go_home")

    def test_paradox_priority_over_operator(self):
        # 同时出现「干员」与「悖论模拟」时，悖论 tab 优先
        self.assertEqual(decide_nav_action(["干员", "悖论模拟"], False), "tap_paradox")

    def test_blank_and_noise_back(self):
        # 纯空白 / 纯噪声 / 空列表 → 返回上一级（新规则第 10 条）
        self.assertEqual(decide_nav_action(["", "   ", "\t"], False), "back")
        self.assertEqual(decide_nav_action([], False), "back")
        self.assertEqual(decide_nav_action(None or [], False), "back")

    def test_operator_exact_strip(self):
        # 带空格的「 干员 」strip 后精确等于 → 仍是干员按钮
        self.assertEqual(decide_nav_action(["  干员  "], False), "tap_operator")

    def test_paradox_contains(self):
        # 「悖论模拟」按包含匹配（可能带其他字）
        self.assertEqual(decide_nav_action(["悖论模拟 维度"], False), "tap_paradox")

    # === 新增：干员列表顶部维度可换（⋯ 维度/排序 面板）场景 ===

    def test_panel_with_paradox(self):
        # 面板已开（同时有「获取时间」「信赖值」）且面板内含「悖论模拟」行
        # → 选中悖论维度并关闭面板
        self.assertEqual(
            decide_nav_action(["悖论模拟82", "获取时间", "信赖值", "防御"], False),
            "select_paradox_close",
        )

    def test_panel_without_paradox(self):
        # 面板已开但面板内没有「悖论模拟」行 → 仅关闭面板
        self.assertEqual(
            decide_nav_action(["获取时间", "信赖值", "攻击", "防御"], False),
            "close_panel",
        )

    def test_defense_dimension_operator_list(self):
        # 干员列表当前是「防御」维度，顶部同时有「等级」「稀有度」→ 打开右上「⋯」面板
        self.assertEqual(
            decide_nav_action(["等级", "稀有度", "防御"], False),
            "open_more",
        )

    def test_panel_open_but_in_grid_done(self):
        # in_grid 最高优先：即使画面像面板打开，已识别到网格仍返回 done
        self.assertEqual(
            decide_nav_action(["获取时间", "信赖值", "悖论模拟82"], True),
            "done",
        )

    def test_panel_priority_over_background_level_rarity(self):
        # 面板打开时背后顶部栏可能 OCR 到「等级」「稀有度」，
        # 但面板判定优先，仍应返回 select_paradox_close
        self.assertEqual(
            decide_nav_action(
                ["等级", "稀有度", "获取时间", "信赖值", "悖论模拟"], False
            ),
            "select_paradox_close",
        )


    # === 新增：安全兜底 —— 误入商城/招募/未知页 / 危险弹窗 / 主页齐全 ===

    def test_shop_page_go_home(self):
        # 误入采购中心/商店页（源石交易所/组合包/时装商店）→ 点小房子回主界面
        self.assertEqual(
            decide_nav_action(["源石交易所", "组合包", "时装商店"], False), "go_home"
        )

    def test_recruit_page_go_home(self):
        # 误入招募页（寻访一次/十次/结果）→ go_home
        self.assertEqual(
            decide_nav_action(["寻访一次", "寻访十次", "寻访结果"], False), "go_home"
        )

    def test_unknown_nonempty_page_go_home(self):
        # 未知非空页（误点到任意活动/加载完成）→ go_home
        self.assertEqual(
            decide_nav_action(["某某活动", "加载完成"], False), "go_home"
        )

    def test_main_page_full_buttons_tap_operator(self):
        # 主界面按钮齐全（含采购中心/公开招募/干员寻访），有 HOME_MARKERS → tap_operator，
        # 绝不能因为主界面也含「采购中心/公开招募/干员寻访」而误判成 go_home
        self.assertEqual(
            decide_nav_action(
                ["终端", "编队", "干员", "采购中心", "公开招募", "干员寻访",
                 "任务", "基建", "仓库"],
                False,
            ),
            "tap_operator",
        )

    def test_payment_dialog_cancel_danger(self):
        # 支付确认弹窗 → 安全取消
        self.assertEqual(
            decide_nav_action(["请选择支付方式", "确认支付", "支付宝支付"], False),
            "cancel_danger",
        )

    def test_gacha_dialog_cancel_danger(self):
        # 抽卡确认弹窗 → 安全取消
        self.assertEqual(
            decide_nav_action(["确认寻访", "是否进行寻访"], False), "cancel_danger"
        )

    def test_empty_texts_back(self):
        # 空文本 → back
        self.assertEqual(decide_nav_action([], False), "back")

    def test_danger_priority_over_home(self):
        # 危险优先于主界面：同时出现主页词与「确认支付」→ cancel_danger
        self.assertEqual(
            decide_nav_action(["终端", "基建", "确认支付"], False), "cancel_danger"
        )

    def test_unknown_settings_page_go_home(self):
        # 设置页（非空、未知）→ go_home（误点未知页回头）
        self.assertEqual(decide_nav_action(["设置", "音量"], False), "go_home")


if __name__ == "__main__":
    unittest.main()
