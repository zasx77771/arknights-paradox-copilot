"""作业检索：查摘要（含命中校验防静默全量）、取详情、解析作业短码。

关键约束（Review Focus）：
- 查作业必须用 stage_id 作 level_keyword；
- 命中必须校验 content.stage_name == stage_id，否则视为未命中（后端在关键词不匹配时
  会静默返回全量，不能把全量当成该关作业）；
- /copilot/get/{id} 的 data.content 是「字符串」，需二次 json.loads；非字符串或解析失败
  必须报错而非静默。
"""
from __future__ import annotations

import json

from arktools.prts.http import BASE_URL, PrtsError, get_data, http_get_json

QUERY_PATH = "/copilot/query"
GET_PATH = "/copilot/get/"


def query_copilots(stage_id: str, order_by: str = "hot", limit: int = 50, client=None) -> list[dict]:
    """按 stage_id 查作业摘要列表（data.data）。"""
    params = {
        "level_keyword": stage_id,
        "order_by": order_by,
        "limit": limit,
        "page": 1,
    }
    envelope = http_get_json(BASE_URL + QUERY_PATH, params, _opener=client)
    data = get_data(envelope)
    if not isinstance(data, dict):
        raise PrtsError(f"作业查询返回的 data 不是对象：{type(data).__name__}")
    rows = data.get("data")
    if rows is None:
        return []
    if not isinstance(rows, list):
        raise PrtsError("作业查询返回的 data.data 不是列表")
    return rows


def _parse_content(content) -> dict | None:
    """把 content 字段解析为 dict；字符串走 json.loads，dict 直接用，其它返回 None。"""
    if isinstance(content, dict):
        return content
    if isinstance(content, str):
        try:
            obj = json.loads(content)
        except json.JSONDecodeError:
            return None
        return obj if isinstance(obj, dict) else None
    return None


def first_matching_copilot_id(stage_id: str, client=None) -> int | None:
    """遍历查询结果，仅当 content.stage_name == stage_id 时命中，返回首个 id。

    防静默全量：关键词不匹配时后端可能返回全量，这里绝不把「第一条」当命中。
    """
    for item in query_copilots(stage_id, client=client):
        obj = _parse_content(item.get("content"))
        if obj is not None and obj.get("stage_name") == stage_id:
            return item.get("id")
    return None


def get_copilot(copilot_id: int, client=None) -> dict:
    """取作业详情。data.content 为字符串→json.loads；非字符串或解析失败抛 PrtsError。"""
    envelope = http_get_json(BASE_URL + GET_PATH + str(copilot_id), _opener=client)
    data = get_data(envelope)
    if not isinstance(data, dict):
        raise PrtsError(f"作业详情返回的 data 不是对象：{type(data).__name__}")
    content = data.get("content")
    if not isinstance(content, str):
        raise PrtsError(
            f"作业详情 data.content 应为字符串，实际为 {type(content).__name__}（copilot_id={copilot_id}）"
        )
    try:
        obj = json.loads(content)
    except json.JSONDecodeError as e:
        raise PrtsError(f"作业详情 content 不是合法 JSON（copilot_id={copilot_id}）：{e}") from e
    if not isinstance(obj, dict):
        raise PrtsError(f"作业详情 content 解析结果不是对象（copilot_id={copilot_id}）")
    return obj


def _to_int(text: str, whole: str) -> int:
    try:
        value = int(text)
    except (TypeError, ValueError):
        raise ValueError(f"非法作业短码：{whole!r}") from None
    if value <= 0:
        raise ValueError(f"非法作业短码（id 必须为正整数）：{whole!r}")
    return value


def parse_shortcode(code: str) -> tuple[str, int]:
    """解析作业短码。

    - prts://s<id> -> ("operation-set", id)
    - prts://<id>  -> ("operation", id)
    - maa://<id>   -> ("legacy", id)
    其它 -> ValueError。
    """
    if not isinstance(code, str):
        raise ValueError(f"非法作业短码：{code!r}")
    c = code.strip()
    # 注意顺序：prts://s 必须先于 prts:// 判断
    if c.startswith("prts://s"):
        return ("operation-set", _to_int(c[len("prts://s"):], code))
    if c.startswith("prts://"):
        return ("operation", _to_int(c[len("prts://"):], code))
    if c.startswith("maa://"):
        return ("legacy", _to_int(c[len("maa://"):], code))
    raise ValueError(f"无法识别的作业短码：{code!r}")
