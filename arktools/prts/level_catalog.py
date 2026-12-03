"""关卡字典：解析 /arknights/level 响应为 Stage 列表，并提供按 stage_id、按干员查找。"""
from __future__ import annotations

from arktools.domain.models import Stage
from arktools.prts.http import BASE_URL, get_data, http_get_json

LEVEL_PATH = "/arknights/level"


def parse_levels(rows: list[dict]) -> list[Stage]:
    """把 /arknights/level 的 data 数组解析为 Stage 列表。

    缺省字段用空串/None 兜底，宽度高度可选。
    """
    stages: list[Stage] = []
    for row in rows or []:
        width = row.get("width")
        height = row.get("height")
        stages.append(
            Stage(
                level_id=row.get("level_id", ""),
                stage_id=row.get("stage_id", ""),
                cat_one=row.get("cat_one", ""),
                cat_two=row.get("cat_two", ""),
                cat_three=row.get("cat_three", ""),
                name=row.get("name", ""),
                width=int(width) if width is not None else None,
                height=int(height) if height is not None else None,
            )
        )
    return stages


class LevelCatalog:
    """关卡字典容器。"""

    def __init__(self, stages: list[Stage] | None = None):
        self.stages: list[Stage] = list(stages or [])
        self._by_stage_id: dict[str, Stage] = {s.stage_id: s for s in self.stages}

    def find(self, stage_id: str) -> Stage | None:
        """按 stage_id 精确查找。"""
        return self._by_stage_id.get(stage_id)

    def paradox_for_operator(self, name: str) -> Stage | None:
        """按干员名找其悖论模拟关卡（is_paradox 且 cat_three 匹配），取首个。"""
        for s in self.stages:
            if s.is_paradox and s.cat_three == name:
                return s
        return None


def load_catalog(client=None) -> LevelCatalog:
    """GET /arknights/level → get_data → parse_levels。

    client 可选，作为底层 _opener 注入（测试用）。
    """
    envelope = http_get_json(BASE_URL + LEVEL_PATH, _opener=client)
    return LevelCatalog(parse_levels(get_data(envelope)))
