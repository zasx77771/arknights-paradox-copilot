"""领域模型：Stage（关卡）、Operator（干员）、ParadoxPlanItem（待执行项）、ParadoxReport（运行报告）。"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Stage:
    """关卡字典中的一条记录。

    stage_id 用于查作业（level_keyword），禁用展示代号（如 1-7）。
    """

    level_id: str
    stage_id: str
    cat_one: str
    cat_two: str
    cat_three: str
    name: str
    width: int | None = None
    height: int | None = None

    @property
    def is_raid(self) -> bool:
        """是否为突袭关卡（stage_id 以 `#f#` 结尾）。"""
        return self.stage_id.endswith("#f#")

    @property
    def is_paradox(self) -> bool:
        """是否为悖论模拟（cat_one 为「悖论模拟」）。"""
        return self.cat_one == "悖论模拟"


@dataclass
class Operator:
    """干员。own=False 表示未拥有（如未解锁的悖论对象）。"""

    name: str
    own: bool = True
    elite: int = 0
    level: int = 0


@dataclass
class ParadoxPlanItem:
    """待执行的一条悖论作业项。copilot_id 用于回填结果，filename 为缓存作业文件路径。"""

    operator_name: str
    stage_id: str
    copilot_id: int
    filename: str


@dataclass
class ParadoxReport:
    """一次悖论编排的运行报告。

    to_run 元素为 ParadoxPlanItem；skipped 元素为 {"operator","reason"}。
    """

    generated_at: str
    dry_run: bool
    to_run: list
    skipped: list
    executed: bool = False
    error: str | None = None
