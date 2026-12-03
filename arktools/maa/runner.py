"""MaaCore 运行封装。

- 复用仓库根 `asst/`（官方 ctypes 绑定的整包拷贝），不做任何改动；
- load() 先校验 MaaCore.dll 是否存在，缺则抛 RuntimeError，避免后续 ctypes 报底层错误；
- run_tasks() 逐个 append_task 后 start，并阻塞等待 running() 变 False；
- get_image() 返回的是 PNG 缓存图，静止场景需先调用 AsstAsyncScreencap 刷新。
"""
from __future__ import annotations

import json
import time
from pathlib import Path


def build_paradox_task(items: list[dict]) -> dict:
    """构造 ParadoxCopilot 任务参数（对象形态，带 id 便于回填结果）。"""
    return {
        "list": [
            {"id": it["id"], "filename": it["filename"]}
            for it in items
        ]
    }


class MaaRunner:
    """MaaCore 的薄封装，供 CLI / job 调用。"""

    def __init__(
        self,
        maa_root,
        adb_path: str,
        address: str,
        config_name: str = "MuMuEmulator12",
        touch_mode: str = "maatouch",
        run_timeout_sec: float = 1800.0,
    ):
        self.maa_root = str(maa_root)
        self.adb_path = adb_path
        self.address = address
        self.config_name = config_name
        self.touch_mode = touch_mode
        # 等待 run_tasks 完成的超时上限（秒），默认 30 分钟
        self.run_timeout = float(run_timeout_sec)
        self._asst = None
        # C 回调指针的持有者：CFUNCTYPE 实例必须保持引用，否则会被 GC 回收
        self._callback_c = None
        # 回调消息缓存：每条形如 {"msg": int, "what": str|None, "details": dict}
        self.messages: list[dict] = []
        # OperBox 识别结果（干员原始字典列表）；收到 OperBox 回调前为 None
        self.last_oper_box: list[dict] | None = None

    # -- 生命周期 ---------------------------------------------------------
    def load(self) -> None:
        """加载 MaaCore.dll 与资源；缺失或加载失败抛 RuntimeError。"""
        dll = Path(self.maa_root) / "MaaCore.dll"
        if not dll.is_file():
            raise RuntimeError(
                f"maa_root 下未找到 MaaCore.dll：{dll}（请确认 MAA 目录正确）"
            )

        # import 放在方法内，避免没装 MAA 时导入模块即失败
        from asst.asst import Asst
        from asst.utils import InstanceOptionType

        try:
            ok = Asst.load(path=self.maa_root)
        except Exception as e:  # noqa: BLE001 - 底层 ctypes/OSError 统一转 RuntimeError
            raise RuntimeError(f"加载 MaaCore 失败：{e}") from e
        if not ok:
            raise RuntimeError(f"加载 MaaCore 资源失败：{self.maa_root}")

        # 官方 Asst.__init__ 走 AsstCreateEx(callback, arg)，callback 必须是
        # Asst.CallBackType(CFUNCTYPE) 实例，不能直接传 bound method。
        self._callback_c = Asst.CallBackType(self._on_callback)  # 保持引用，防 GC
        self._asst = Asst(callback=self._callback_c)
        # 触控模式：若绑定支持则设置，失败不影响主流程
        try:
            self._asst.set_instance_option(InstanceOptionType.touch_type, self.touch_mode)
        except Exception:  # noqa: BLE001 - 老版本资源可能不认该选项
            pass

    def connect(self) -> bool:
        """连接设备（adb address config）；config_name 失败时回退 "General" 再试一次。"""
        self._ensure_loaded()
        if self._asst.connect(self.adb_path, self.address, self.config_name):
            return True
        if self.config_name != "General":
            return bool(self._asst.connect(self.adb_path, self.address, "General"))
        return False

    def run_tasks(self, tasks: list[tuple[str, dict]]) -> None:
        """逐个添加任务并 start，等待 running() 结束；start 失败或等待超时抛 RuntimeError。"""
        self._ensure_loaded()
        for type_name, params in tasks:
            self._asst.append_task(type_name, params or {})
        if not self._asst.start():
            raise RuntimeError("AsstStart failed")
        # 轮询等待任务结束（MaaCore 无阻塞式 start），带超时上限
        deadline = time.monotonic() + self.run_timeout
        while self._asst.running():
            if time.monotonic() > deadline:
                try:
                    self._asst.stop()
                except Exception:  # noqa: BLE001 - 超时清理不掩盖原始错误
                    pass
                raise RuntimeError(
                    f"等待任务完成超时（>{self.run_timeout:.0f}s），已请求 stop"
                )
            time.sleep(0.3)

    def get_image(self, size_bytes: int | None = None) -> bytes | None:
        """获取上一次截图。

        注意：返回的是 **PNG 缓存图**（不是裸 RGB）；静止场景下需先调用
        AsstAsyncScreencap 刷新，否则可能拿到旧帧。size_bytes 为缓冲区字节数，
        缺省按 1280*720*4 估算。
        """
        self._ensure_loaded()
        size = size_bytes if size_bytes is not None else 1280 * 720 * 4
        return self._asst.get_image(size)

    def close(self) -> None:
        """停止当前任务并释放实例（资源留给对象析构处理）。"""
        if self._asst is None:
            return
        try:
            self._asst.stop()
        except Exception:  # noqa: BLE001 - 关闭阶段不抛
            pass
        self._asst = None

    # -- 内部 -------------------------------------------------------------
    def _on_callback(self, msg: int, details, arg) -> None:
        """Asst 回调入口（在 MaaCore 线程被调用）。

        details 为 UTF-8 JSON 字节（个别版本可能是 str），这里宽容解码成 dict，
        再交给可单测的纯逻辑 `_handle_message`。
        """
        try:
            if isinstance(details, (bytes, bytearray)):
                text = bytes(details).decode("utf-8")
            elif isinstance(details, str):
                text = details
            else:
                text = ""
            data = json.loads(text) if text.strip() else {}
        except (UnicodeDecodeError, ValueError):
            # 非 JSON / 非法编码的回调不应影响主流程
            data = {}
        if not isinstance(data, dict):
            data = {}
        self._handle_message(msg, data)

    def _handle_message(self, msg: int, details: dict) -> None:
        """处理单条回调（不依赖 Asst，供单测直接调用）。

        - 缓存每条消息（保留 what 便于排查）；
        - 识别到 OperBox 结果（what=OperBoxInfo，或 details 中带干员数组）时，
          把干员数组解析进 self.last_oper_box。
        """
        if not isinstance(details, dict):
            details = {}

        what = details.get("what")
        self.messages.append({"msg": msg, "what": what, "details": details})

        # OperBox 的识别结果既可能包在子字段 details 里，也可能就在顶层
        payload = details.get("details")
        if not isinstance(payload, dict):
            payload = details

        if not self._is_oper_box(what, payload):
            return

        opers = self._extract_oper_array(payload)
        if opers is None:
            return
        # 识别中途（done=false）常回传空数组，避免用空覆盖已有结果
        if opers or self.last_oper_box is None:
            self.last_oper_box = opers

    @staticmethod
    def _is_oper_box(what, payload: dict) -> bool:
        """判断一条回调是否为 OperBox 识别结果。"""
        if isinstance(what, str) and what in ("OperBoxInfo", "OperBox"):
            return True
        if isinstance(payload, dict) and any(
            isinstance(payload.get(k), list)
            for k in ("own_opers", "all_opers")
        ):
            return True
        return False

    @staticmethod
    def _extract_oper_array(payload: dict) -> list[dict] | None:
        """从 OperBox details 中宽容地取出干员数组；取不到返回 None。

        优先 own_opers（含精英化/等级），其次 all_opers，再退到常见键名。
        """
        if not isinstance(payload, dict):
            return None
        for key in ("own_opers", "all_opers", "opers", "oper", "data"):
            val = payload.get(key)
            if isinstance(val, list):
                return [it for it in val if isinstance(it, dict)]
        return None

    def _ensure_loaded(self) -> None:
        if self._asst is None:
            raise RuntimeError("MaaRunner 尚未 load()，请先调用 load()")
