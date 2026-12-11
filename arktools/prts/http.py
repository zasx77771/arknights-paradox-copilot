"""作业站 HTTP 客户端（标准库 urllib，无第三方依赖）。

规则：
- base = https://prts.maa.plus（无 /api 前缀），字段 snake_case；
- 顶层 status_code == 200 才算成功，否则抛 PrtsError；
- HTTP 非 200 也抛 PrtsError；
- _opener 供测试注入，签名 (req, timeout) -> 类文件对象（需有 .read()/.status/上下文管理）。
"""
from __future__ import annotations

import json
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

BASE_URL = "https://prts.maa.plus"

DEFAULT_TIMEOUT = 15.0


class PrtsError(Exception):
    """作业站请求失败或返回错误信封时抛出。"""


def _build_url(url: str, params: dict | None) -> str:
    if not params:
        return url
    # doseq=True 支持列表参数（如 level_keyword 多值）
    query = urlencode(params, doseq=True)
    sep = "&" if "?" in url else "?"
    return f"{url}{sep}{query}"


def http_get_json(
    url: str,
    params: dict | None = None,
    timeout: float = DEFAULT_TIMEOUT,
    _opener=None,
    _retries: int = 2,
) -> dict:
    """GET 请求并返回完整的信封 dict。

    对 URLError（含包裹在其中的 SSL 错误）做瞬时重试：最多重试 _retries 次
    （总尝试 _retries + 1 次），每次之间 time.sleep(min(2.0, 0.5 * attempt))。
    HTTPError 不重试，直接转 PrtsError。

    Args:
        url: 绝对 URL（通常以 BASE_URL 拼接）。
        params: 查询参数；列表值会以 doseq 方式展开。
        timeout: 超时秒数。
        _opener: 测试注入；默认 urlopen(req, timeout=timeout)。
        _retries: URLError 的最大重试次数（向后兼容，默认 2）。
    """
    full_url = _build_url(url, params)
    opener = _opener if _opener is not None else (lambda r, timeout=DEFAULT_TIMEOUT: urlopen(r, timeout=timeout))

    attempt = 0
    while True:
        attempt += 1
        # 每次尝试重新构造 Request，避免复用已消费的请求对象
        req = Request(full_url, method="GET", headers={"User-Agent": "arktools/1.0"})
        try:
            resp = opener(req, timeout)
            break
        except HTTPError as e:
            # HTTP 非 200 不重试
            raise PrtsError(f"HTTP 错误：{e.code} {full_url}") from e
        except URLError as e:
            # 网络/SSL 错误：可重试
            if attempt > _retries:
                raise PrtsError(f"网络错误：{e.reason} {full_url}") from e
            time.sleep(min(2.0, 0.5 * attempt))

    status = getattr(resp, "status", None)
    try:
        with resp as r:
            raw = r.read()
    except Exception as e:  # noqa: BLE001 - 读响应体失败统一转 PrtsError
        raise PrtsError(f"读取响应失败：{full_url}：{e}") from e

    if status is not None and status != 200:
        raise PrtsError(f"HTTP 状态异常：{status} {full_url}")

    try:
        text = raw.decode("utf-8") if isinstance(raw, (bytes, bytearray)) else str(raw)
        envelope = json.loads(text)
    except (UnicodeDecodeError, json.JSONDecodeError) as e:
        raise PrtsError(f"响应不是合法 JSON：{full_url}：{e}") from e

    if not isinstance(envelope, dict):
        raise PrtsError(f"响应信封顶层不是对象：{full_url}")

    code = envelope.get("status_code")
    if code != 200:
        msg = envelope.get("message", "")
        raise PrtsError(f"接口返回错误：status_code={code} message={msg} {full_url}")

    return envelope


def get_data(envelope: dict) -> dict:
    """取出信封中的 data 字段。"""
    if not isinstance(envelope, dict) or "data" not in envelope:
        raise PrtsError("响应信封缺少 data 字段")
    return envelope["data"]
