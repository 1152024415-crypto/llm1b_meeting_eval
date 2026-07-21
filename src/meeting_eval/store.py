from __future__ import annotations

import json
import os
from dataclasses import asdict
from pathlib import Path
from typing import Any

from .domain import MeetingDecision, PredictionRecord


class StoreError(RuntimeError):
    """Raised when persisted prediction records are invalid."""


def _record_from_payload(payload: dict[str, Any]) -> PredictionRecord:
    decision_value = payload.get("decision")
    decision = MeetingDecision(decision_value) if decision_value is not None else None
    return PredictionRecord(
        condition=str(payload["condition"]),
        relative_txt=str(payload["relative_txt"]),
        relative_wav=(
            str(payload["relative_wav"]) if payload.get("relative_wav") is not None else None
        ),
        input_sha256=str(payload["input_sha256"]),
        input_chars=int(payload["input_chars"]),
        model_sha256=str(payload["model_sha256"]),
        prompt_sha256=str(payload["prompt_sha256"]),
        raw_response=(
            str(payload["raw_response"]) if payload.get("raw_response") is not None else None
        ),
        repaired_response=(
            str(payload["repaired_response"])
            if payload.get("repaired_response") is not None
            else None
        ),
        summary=str(payload["summary"]) if payload.get("summary") is not None else None,
        decision=decision,
        confidence=(
            float(payload["confidence"]) if payload.get("confidence") is not None else None
        ),
        attempts=int(payload["attempts"]),
        elapsed_seconds=float(payload["elapsed_seconds"]),
        status=str(payload["status"]),
        error=str(payload["error"]) if payload.get("error") is not None else None,
        extra=dict(payload.get("extra") or {}),
    )


class PredictionStore:
    def __init__(self, path: Path) -> None:
        self.path = path.resolve()
        self.warnings: list[str] = []

    def append(self, record: PredictionRecord) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        line = json.dumps(asdict(record), ensure_ascii=False, separators=(",", ":"))
        with self.path.open("a", encoding="utf-8", newline="\n") as output:
            output.write(line + "\n")
            output.flush()
            os.fsync(output.fileno())

    def records(self) -> list[PredictionRecord]:
        self.warnings = []
        if not self.path.exists():
            return []
        try:
            text = self.path.read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            raise StoreError(f"无法读取结果文件 {self.path}：{exc}") from exc

        lines = text.splitlines()
        records: list[PredictionRecord] = []
        for index, line in enumerate(lines):
            if not line.strip():
                continue
            try:
                payload = json.loads(line)
                if not isinstance(payload, dict):
                    raise TypeError("JSONL 行不是对象")
                records.append(_record_from_payload(payload))
            except (KeyError, TypeError, ValueError, json.JSONDecodeError) as exc:
                is_truncated_last = index == len(lines) - 1 and not text.endswith(("\n", "\r"))
                if is_truncated_last:
                    self.warnings.append(f"忽略了未完整写入的 JSONL 末行：{exc}")
                    continue
                raise StoreError(f"结果文件第 {index + 1} 行无效：{exc}") from exc
        return records

    def completed_keys(self) -> set[tuple[str, str, str, str, str]]:
        return {
            (
                record.condition,
                record.relative_txt,
                record.input_sha256,
                record.model_sha256,
                record.prompt_sha256,
            )
            for record in self.records()
            if record.status != "error"
        }


def current_records(records: list[PredictionRecord]) -> list[PredictionRecord]:
    order: list[tuple[str, str, str, str, str]] = []
    latest: dict[tuple[str, str, str, str, str], PredictionRecord] = {}
    for record in records:
        key = (
            record.condition,
            record.relative_txt,
            record.input_sha256,
            record.model_sha256,
            record.prompt_sha256,
        )
        if key not in latest:
            order.append(key)
        latest[key] = record
    return [latest[key] for key in order]
