from __future__ import annotations

import csv
from collections.abc import Iterable
from pathlib import Path

from .discovery import DiscoveryIssue
from .domain import MeetingDecision, PredictionRecord


def _display_decision(decision: MeetingDecision | None) -> str:
    return {
        MeetingDecision.YES: "是",
        MeetingDecision.NO: "否",
        MeetingDecision.UNKNOWN: "无法判断",
        None: "格式错误",
    }[decision]


def write_predictions_csv(records: Iterable[PredictionRecord], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = [
        "condition",
        "txt_file",
        "wav_file",
        "summary",
        "meeting",
        "confidence",
        "status",
        "attempts",
        "elapsed_seconds",
        "error",
    ]
    with path.open("w", encoding="utf-8-sig", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=fieldnames)
        writer.writeheader()
        for record in records:
            writer.writerow(
                {
                    "condition": record.condition,
                    "txt_file": record.relative_txt,
                    "wav_file": record.relative_wav or "",
                    "summary": record.summary or "",
                    "meeting": _display_decision(record.decision),
                    "confidence": "" if record.confidence is None else f"{record.confidence:g}",
                    "status": record.status,
                    "attempts": record.attempts,
                    "elapsed_seconds": f"{record.elapsed_seconds:.3f}",
                    "error": record.error or "",
                }
            )


def _condition_order(
    records: list[PredictionRecord], configured: tuple[str, ...]
) -> list[str]:
    seen = {record.condition for record in records}
    ordered = [condition for condition in configured if condition in seen]
    ordered.extend(sorted(seen.difference(ordered), key=str.casefold))
    return ordered


def _row(name: str, records: list[PredictionRecord]) -> str:
    total = len(records)
    yes = sum(record.decision == MeetingDecision.YES for record in records)
    no = sum(record.decision == MeetingDecision.NO for record in records)
    unknown = sum(record.decision == MeetingDecision.UNKNOWN for record in records)
    format_errors = sum(record.status == "format_error" for record in records)
    errors = sum(record.status == "error" for record in records)
    rate = (yes / total * 100.0) if total else 0.0
    confidences = [record.confidence for record in records if record.confidence is not None]
    average = sum(confidences) / len(confidences) if confidences else 0.0
    return (
        f"| {name} | {total} | {yes} | {no} | {unknown} | {format_errors} | {errors} "
        f"| {rate:.2f}% | {average:.2f} |"
    )


def build_summary(
    records: Iterable[PredictionRecord],
    issues: Iterable[DiscoveryIssue],
    conditions: tuple[str, ...],
) -> str:
    all_records = list(records)
    all_issues = list(issues)
    lines = [
        "# 会议场景推理评测汇总",
        "",
        "| 条件 | 总数 | 是 | 否 | 无法判断 | 格式错误 | 运行错误 | 会议识别率 | 平均置信度 |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
        _row("总体", all_records),
    ]
    for condition in _condition_order(all_records, conditions):
        lines.append(_row(condition, [r for r in all_records if r.condition == condition]))
    lines.extend(
        [
            "",
            f"数据发现警告：{len(all_issues)} 条。详情见 `errors.log`。",
            "",
            "## 解释限制",
            "",
            "- 真实数据没有非会议对照样本，因此本报告只描述会议识别率，不能衡量误报或通用场景分类能力。",
            "- 置信度是模型未校准的自评值，只适合在相同模型、提示词和参数下做描述性比较。",
            "- 如果四组 TXT 不是相同话语的平行采集，组间差异不能完全归因于距离或附加噪声。",
            "",
        ]
    )
    return "\n".join(lines)


def write_summary(
    records: Iterable[PredictionRecord],
    issues: Iterable[DiscoveryIssue],
    conditions: tuple[str, ...],
    path: Path,
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(build_summary(records, issues, conditions), encoding="utf-8")


def write_errors(
    records: Iterable[PredictionRecord],
    issues: Iterable[DiscoveryIssue],
    path: Path,
) -> None:
    lines: list[str] = []
    for issue in issues:
        lines.append(
            f"DISCOVERY\t{issue.code}\t{issue.condition}\t{issue.relative_path}\t{issue.message}"
        )
    for record in records:
        if record.status != "ok" or record.error:
            lines.append(
                f"PREDICTION\t{record.status}\t{record.condition}\t{record.relative_txt}\t{record.error or ''}"
            )
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8-sig")
