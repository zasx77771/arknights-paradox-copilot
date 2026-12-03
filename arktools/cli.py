"""CLI 入口：`python -m arktools.cli paradox [--execute] [--config P] [--out P]`。

默认 dry-run（只查计划、不战斗）；`--execute` 才真正下发 ParadoxCopilot。
实机装配拆成可 patch 的 build_runner / collect_operators，便于离线单测。
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from arktools.config import load_config
from arktools.domain.models import Operator, ParadoxReport
from arktools.domain.state import StateStore
from arktools.jobs.paradox_job import run_paradox
from arktools.maa.runner import MaaRunner
from arktools.prts.copilot_repo import first_matching_copilot_id, get_copilot
from arktools.prts.level_catalog import load_catalog


# -- 参数 ---------------------------------------------------------------
def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="arktools", description="明日方舟查漏补缺（一期：悖论全自动）"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    sp = sub.add_parser("paradox", help="列出/执行未完成的悖论模拟")
    sp.add_argument(
        "--execute",
        action="store_true",
        help="真正下发战斗（默认 dry-run，只列清单）",
    )
    sp.add_argument("--config", default=None, help="配置文件路径（默认内置）")
    sp.add_argument("--out", default=None, help="Markdown 报告输出路径")
    return parser


# -- 装配（可被测试 patch）------------------------------------------------
def build_runner(cfg) -> MaaRunner:
    """按配置构造 MaaRunner。"""
    return MaaRunner(
        cfg.maa_root,
        cfg.adb_path,
        cfg.address,
        cfg.config_name,
        cfg.touch_mode,
    )


def collect_operators(runner) -> list[Operator]:
    """跑 StartUp + OperBox，解析干员列表；无法解析时返回空列表并记录，不抛。"""
    try:
        runner.run_tasks(
            [
                (
                    "StartUp",
                    {"client_type": "Official", "start_game_enabled": True},
                ),
                ("OperBox", {}),
            ]
        )
    except Exception as e:  # noqa: BLE001 - 取干员失败不应中断整轮
        _warn(f"获取干员列表的 MAA 任务失败：{e}")
        return []

    raw = getattr(runner, "last_oper_box", None)
    if raw is None:
        raw = _extract_oper_box(runner)
    if not raw:
        _warn("未能从 OperBox 结果中解析到干员，按空列表处理")
        return []

    if isinstance(raw, dict):
        raw = raw.get("opers") or raw.get("data") or []
    if not isinstance(raw, list):
        _warn("OperBox 结果不是列表，按空列表处理")
        return []

    operators: list[Operator] = []
    for item in raw:
        if not isinstance(item, dict):
            continue
        name = item.get("name") or item.get("id")
        if not name:
            continue
        try:
            operators.append(
                Operator(
                    name=str(name),
                    own=bool(item.get("own", True)),
                    elite=int(item.get("elite", 0) or 0),
                    level=int(item.get("level", 0) or 0),
                )
            )
        except (TypeError, ValueError):
            continue
    return operators


def _extract_oper_box(runner):
    """从 runner 上尽力取 OperBox 原始结果；取不到返回 []。"""
    for attr in ("get_oper_box", "oper_box", "last_oper_box", "operbox"):
        obj = getattr(runner, attr, None)
        if obj is None:
            continue
        try:
            val = obj() if callable(obj) else obj
        except Exception:  # noqa: BLE001
            continue
        if val:
            return val
    return []


def _make_resolve_copilot(cfg):
    """构造 resolve_copilot：查 id → 下载详情 → 缓存到 cache_dir/<id>.json。"""

    def resolve(stage_id: str):
        copilot_id = first_matching_copilot_id(stage_id)
        if copilot_id is None:
            return None
        cache_dir = Path(cfg.cache_dir)
        cache_dir.mkdir(parents=True, exist_ok=True)
        fp = cache_dir / f"{copilot_id}.json"
        if not fp.is_file():
            detail = get_copilot(copilot_id)
            fp.write_text(
                json.dumps(detail, ensure_ascii=False, indent=2), encoding="utf-8"
            )
        return (copilot_id, str(fp))

    return resolve


# -- 主流程 -------------------------------------------------------------
def main(argv: list[str]) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    dry_run = not args.execute
    cfg = load_config(args.config)

    runner = build_runner(cfg)
    runner.load()
    if not runner.connect():
        print("[错误] 设备连接失败，未执行任何任务", file=sys.stderr)
        return 1

    try:
        operators = collect_operators(runner)
        catalog = load_catalog()
        state = StateStore(cfg.state_path)
        report = run_paradox(
            cfg,
            client=None,
            runner=runner,
            operators=operators,
            catalog=catalog,
            resolve_copilot=_make_resolve_copilot(cfg),
            state=state,
            dry_run=dry_run,
        )
    finally:
        try:
            runner.close()
        except Exception:  # noqa: BLE001 - 关闭失败不影响结果
            pass

    _print_summary(report, dry_run)
    md_path = _write_markdown(report, args.out or cfg.result_dir)
    print(f"报告已写入：{md_path}")
    return 0


def _print_summary(report: ParadoxReport, dry_run: bool) -> None:
    mode = "dry-run（未执行）" if dry_run else "execute"
    print(f"=== 悖论查漏补缺 · {mode} ===")
    print(f"待执行：{len(report.to_run)}  跳过：{len(report.skipped)}")
    for it in report.to_run:
        print(
            f"  [待打] {it.operator_name} · {it.stage_id} · 作业 {it.copilot_id}"
        )
    for sk in report.skipped:
        print(f"  [跳过] {sk.get('operator')}：{sk.get('reason')}")


def _write_markdown(report: ParadoxReport, out) -> Path:
    """写 Markdown 报告；out 以 .md 结尾视为文件，否则视为目录。"""
    p = Path(out)
    if p.suffix.lower() == ".md":
        md_path = p
    else:
        p.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        md_path = p / f"paradox_report_{stamp}.md"
    md_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text(_render_markdown(report), encoding="utf-8")
    return md_path


def _render_markdown(report: ParadoxReport) -> str:
    mode = "dry-run" if report.dry_run else "execute"
    lines = [
        "# 悖论查漏补缺报告",
        "",
        f"- 生成时间：{report.generated_at}",
        f"- 模式：{mode}",
        f"- 已实际执行：{'是' if report.executed else '否'}",
        f"- 待执行：{len(report.to_run)} 条",
        f"- 跳过：{len(report.skipped)} 条",
        "",
        "## 待执行",
        "",
    ]
    if report.to_run:
        lines.append("| 干员 | 关卡 | 作业ID | 作业文件 |")
        lines.append("| --- | --- | --- | --- |")
        for it in report.to_run:
            lines.append(
                f"| {it.operator_name} | {it.stage_id} | {it.copilot_id} | {it.filename} |"
            )
    else:
        lines.append("（无）")

    lines.extend(["", "## 跳过", ""])
    if report.skipped:
        lines.append("| 干员 | 原因 |")
        lines.append("| --- | --- |")
        for sk in report.skipped:
            lines.append(f"| {sk.get('operator')} | {sk.get('reason')} |")
    else:
        lines.append("（无）")
    lines.append("")
    return "\n".join(lines)


def _warn(msg: str) -> None:
    print(f"[警告] {msg}", file=sys.stderr)


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main(sys.argv[1:]))
