"""悖论编排 job：计划 → 可选执行 → 落状态与报告。

约定：
- dry_run=True 时**绝不触碰 runner**，只产出计划与报告；
- dry_run=False 时若 to_run 非空，下发一条 ParadoxCopilot 任务，成功后逐条标记完成；
- 无论 dry/exec 都把 ParadoxReport 以 JSON 写入 cfg.result_dir（目录不存在则创建）。
"""
from __future__ import annotations

import json
from dataclasses import asdict
from datetime import datetime
from pathlib import Path

from arktools.domain.models import ParadoxReport
from arktools.domain.paradox_plan import plan_paradox
from arktools.maa.runner import build_paradox_task


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def run_paradox(
    cfg,
    *,
    client,
    runner,
    operators,
    catalog,
    resolve_copilot,
    state,
    dry_run: bool,
) -> ParadoxReport:
    """执行一次悖论编排，返回 ParadoxReport。"""
    to_run, skipped = plan_paradox(
        operators, catalog, resolve_copilot, state.completed_ids()
    )

    report = ParadoxReport(
        generated_at=_now(),
        dry_run=dry_run,
        to_run=to_run,
        skipped=skipped,
        executed=False,
    )

    # 执行段：run_tasks 无论成功/异常都不向外抛（异常记入 report.error）；
    # 无论成败都在 finally 落盘报告 JSON，保证报告不丢。
    try:
        if not dry_run and to_run:
            report.executed = True
            items = [{"id": it.copilot_id, "filename": it.filename} for it in to_run]
            try:
                runner.run_tasks([("ParadoxCopilot", build_paradox_task(items))])
            except Exception as ex:  # noqa: BLE001 - 战斗失败不外溢，记 failed
                report.error = str(ex)
                for it in to_run:
                    state.record_result(it.stage_id, "failed")
                _safe_save(state)
            else:
                for it in to_run:
                    state.mark_completed(it.stage_id)
                    state.record_result(it.stage_id, "success")
                _safe_save(state)
    finally:
        _write_report(cfg, report)
    return report


def _safe_save(state) -> None:
    """落状态失败不拖垮主流程（报告仍会在 finally 写入）。"""
    try:
        state.save()
    except Exception:  # noqa: BLE001
        pass


def _write_report(cfg, report: ParadoxReport) -> Path:
    """把报告以 JSON 落盘到 cfg.result_dir，返回文件路径。"""
    out_dir = Path(cfg.result_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    path = out_dir / f"paradox_report_{stamp}.json"
    payload = {
        "generated_at": report.generated_at,
        "dry_run": report.dry_run,
        "executed": report.executed,
        "error": report.error,
        "to_run": [asdict(it) for it in report.to_run],
        "skipped": report.skipped,
    }
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return path
