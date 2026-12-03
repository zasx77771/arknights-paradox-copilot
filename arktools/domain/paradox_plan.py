"""悖论计划（纯函数）：按干员顺序遍历，产出待执行项与跳过项。

规则顺序（每个 own=True 的干员）：
1. 查其悖论模拟关卡，无 → skipped("无悖论模拟")；
2. 已在 completed_ids → skipped("已完成")；
3. resolve_copilot(stage_id) 无命中 → skipped("缺作业")；
4. 否则加入 to_run。
own=False 的干员直接忽略（既不执行也不记跳过）。
"""
from __future__ import annotations

from arktools.domain.models import Operator, ParadoxPlanItem


def plan_paradox(
    operators: list[Operator],
    catalog,
    resolve_copilot,
    completed_ids: set[str],
) -> tuple[list[ParadoxPlanItem], list[dict]]:
    to_run: list[ParadoxPlanItem] = []
    skipped: list[dict] = []

    for op in operators:
        if not op.own:
            continue

        name = op.name
        stage = catalog.paradox_for_operator(name)
        if stage is None:
            skipped.append({"operator": name, "reason": "无悖论模拟"})
            continue

        stage_id = stage.stage_id
        if stage_id in completed_ids:
            skipped.append({"operator": name, "reason": "已完成"})
            continue

        resolved = resolve_copilot(stage_id)
        if not resolved:
            skipped.append({"operator": name, "reason": "缺作业"})
            continue

        copilot_id, filename = resolved
        to_run.append(
            ParadoxPlanItem(
                operator_name=name,
                stage_id=stage_id,
                copilot_id=int(copilot_id),
                filename=filename,
            )
        )

    return to_run, skipped
