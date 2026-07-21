from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from enum import StrEnum
from typing import Any


class MeetingDecision(StrEnum):
    YES = "yes"
    NO = "no"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class Sample:
    condition: str
    txt_path: Path
    relative_txt: Path
    wav_path: Path | None
    relative_wav: Path | None


@dataclass(frozen=True)
class ParsedResponse:
    summary: str | None
    decision: MeetingDecision | None
    confidence: float | None
    format_error: bool
    errors: tuple[str, ...] = ()


@dataclass(frozen=True)
class PredictionRecord:
    condition: str
    relative_txt: str
    relative_wav: str | None
    input_sha256: str
    input_chars: int
    model_sha256: str
    prompt_sha256: str
    raw_response: str | None
    repaired_response: str | None
    summary: str | None
    decision: MeetingDecision | None
    confidence: float | None
    attempts: int
    elapsed_seconds: float
    status: str
    error: str | None
    extra: dict[str, Any] = field(default_factory=dict)

