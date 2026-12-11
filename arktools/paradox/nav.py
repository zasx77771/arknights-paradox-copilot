"""从任意页面导航回「悖论模拟」列表的纯逻辑判定。

`decide_nav_action` 只根据当前画面的 OCR 文本与被调用方传入的「是否已在网格」
决定下一步动作，不 import 任何设备 / adb / OCR 运行库，可完全离线单测。

坐标定位不在这里做：点击坐标由调用方复用 `stream_run.find_text`（截图原坐标）
或按「精确匹配」自行取框中心，本模块保持纯函数。
"""

PARADOX_TAB = "悖论模拟"
OPERATOR_BTN = "干员"
PANEL_GET_TIME = "获取时间"  # 「⋯」维度/排序面板内的字段，用于识别面板已打开
PANEL_TRUST = "信赖值"
LEVEL_DIM = "等级"  # 干员列表顶部维度栏
RARITY_DIM = "稀有度"

# 仅主界面才有的底部导航词：用来把「主界面」和「采购/招募等其它页」区分开。
HOME_MARKERS = ("终端", "基建", "仓库")
# 支付 / 抽卡确认弹窗：一旦出现必须安全取消，绝不确认。
DANGER_MARKERS = ("请选择支付方式", "确认支付", "确认寻访", "是否进行寻访")
# 采购中心 / 商店 / 招募等「主页没有」的页面级词：用来判定当前不在主界面、需要回主页。
# 注意：不要把「采购中心 / 公开招募 / 干员寻访 / 寻访」单独放进这里——这些文字
# 在主界面底部导航里也有，单独作为标记会把主界面误判成错误页。只用主页没有的页面级词。
WRONG_MARKERS = (
    "源石交易所",
    "组合包",
    "时装商店",
    "凭证交易所",
    "信用交易所",
    "寻访一次",
    "寻访十次",
    "寻访结果",
)


def _contains_any(items, markers):
    """items 里任一条**包含** markers 中任一个词，返回 True。"""
    return any(m in t for t in items for m in markers)


def decide_nav_action(texts, in_grid):
    """根据当前画面文本与是否已在网格，返回下一步导航动作。

    参数：
        texts: 当前画面 OCR 出的文本行列表（可能含空格 / 噪声，元素可为空串）。
        in_grid: 当前是否已识别到悖论卡片网格。

    返回（单个字符串，取其一）：
        "done"                  已在网格，无需导航；
        "cancel_danger"         检测到支付 / 抽卡确认弹窗：安全取消，绝不确认；
        "select_paradox_close"  「⋯」面板已打开且含「悖论模拟」行：点该行切换维度并关闭面板；
        "close_panel"           「⋯」面板已打开但无「悖论模拟」行：仅关闭面板；
        "tap_operator"          主界面出现「干员」按钮，应点击进入干员列表；
        "go_home"               误入采购 / 商店 / 招募 / 任意未知页面：点左上「小房子」回主界面；
        "tap_paradox"           画面出现「悖论模拟」字样（顶部维度 tab），应点击激活维度；
        "open_more"             干员列表顶部维度可换（出现「等级」「稀有度」）但看不到悖论：
                                点右上「⋯」打开维度/排序面板；
        "back"                  文本为空 / 纯噪声（未知时退化为返回上一级）。

    判定优先级（务必按此，严格自上而下）：
        1. in_grid 为 True → "done"；
        2. 任一文本**包含** DANGER_MARKERS 中任一词 → "cancel_danger"
           （支付 / 抽卡确认弹窗：要取消，不能确认）；
        3. 「⋯」面板已打开（文本里同时含「获取时间」与「信赖值」）：
           a. 若还存在含「悖论模拟」的文本 → "select_paradox_close"；
           b. 否则 → "close_panel"；
        4. 含 HOME_MARKERS 任一（主界面）→ "tap_operator"；
        5. 含 WRONG_MARKERS 任一（采购 / 商店 / 招募页）→ "go_home"；
        6. 任一文本**包含**「悖论模拟」→ "tap_paradox"（顶部维度 tab 可见时可直点）；
        7. 同时含「等级」与「稀有度」→ "open_more"（干员列表、当前是别的维度）；
        8. 存在文本 strip 后**精确等于**「干员」→ "tap_operator"（不能用包含，
           避免把「干员寻访」误判成干员按钮）；
        9. 文本非空但以上都不匹配（**误点到的未知页面也要回头**）→ "go_home"；
        10. 文本为空 / 纯噪声 → "back"。

    注意：面板打开时其背后顶部栏可能 OCR 到「等级」「稀有度」，但第 3 条优先，
    先处理面板，不会被误判为 open_more；危险弹窗（第 2 条）优先于一切页面判断。
    """
    if in_grid:
        return "done"
    items = [str(t).strip() for t in (texts or []) if t is not None]
    items = [t for t in items if t]  # 去掉空串 / 纯空白
    # 2. 支付 / 抽卡确认弹窗 → 安全取消（最高安全优先级，压过主页判断）
    if _contains_any(items, DANGER_MARKERS):
        return "cancel_danger"
    # 3. 面板已打开：同时出现「获取时间」与「信赖值」
    if any(PANEL_GET_TIME in t for t in items) and any(PANEL_TRUST in t for t in items):
        if any(PARADOX_TAB in t for t in items):
            return "select_paradox_close"
        return "close_panel"
    # 4. 主界面（含底部导航词）→ 点「干员」进入干员列表
    if _contains_any(items, HOME_MARKERS):
        return "tap_operator"
    # 5. 采购 / 商店 / 招募等页面 → 回主界面
    if _contains_any(items, WRONG_MARKERS):
        return "go_home"
    # 6. 顶部维度 tab 可见「悖论模拟」→ 直接点
    if any(PARADOX_TAB in t for t in items):
        return "tap_paradox"
    # 7. 干员列表顶部维度可换（等级 + 稀有度）但看不到悖论 → 打开「⋯」面板
    if any(LEVEL_DIM in t for t in items) and any(RARITY_DIM in t for t in items):
        return "open_more"
    # 8. 主界面「干员」按钮（精确匹配，避免「干员寻访」）
    if any(t == OPERATOR_BTN for t in items):
        return "tap_operator"
    # 9. 非空但未命中任何已知页面 → 误点未知页，回头回主界面
    if items:
        return "go_home"
    # 10. 空 / 纯噪声 → 返回上一级
    return "back"
