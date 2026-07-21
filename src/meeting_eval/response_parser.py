from __future__ import annotations

import re

from .domain import MeetingDecision, ParsedResponse


_SUMMARY_RE = re.compile(r"^\s*总结\s*[:：]\s*(.*?)\s*$", re.MULTILINE)
_DECISION_RE = re.compile(r"^\s*开会\s*[?？]?\s*[:：]\s*(.*?)\s*$", re.MULTILINE)
_CONFIDENCE_RE = re.compile(r"^\s*置信度\s*[:：]\s*(.*?)\s*$", re.MULTILINE)
_NUMBER_RE = re.compile(r"[-+]?\d+(?:\.\d+)?")


def _first_value(pattern: re.Pattern[str], raw: str) -> str | None:
    match = pattern.search(raw)
    if match is None:
        return None
    value = match.group(1).strip()
    return value or None


def _decision(value: str | None) -> MeetingDecision | None:
    if value is None:
        return None
    normalized = value.strip().casefold()
    token = re.split(r"[\s，,。；;（(]", normalized, maxsplit=1)[0]
    if token in {"否", "不是", "没有开会", "未开会", "no"}:
        return MeetingDecision.NO
    if token in {"无法判断", "不确定", "证据不足", "unknown", "uncertain"}:
        return MeetingDecision.UNKNOWN
    if token in {"是", "是的", "正在开会", "yes"}:
        return MeetingDecision.YES
    return None


def _confidence(value: str | None) -> tuple[float | None, str | None]:
    if value is None:
        return None, "缺少置信度"
    match = _NUMBER_RE.search(value)
    if match is None:
        return None, "无法识别置信度"
    number = float(match.group(0))
    if "%" not in value and 0.0 <= number <= 1.0:
        number *= 100.0
    if number < 0.0 or number > 100.0:
        return None, "置信度超出 0-100"
    return number, None


def parse_response(raw: str) -> ParsedResponse:
    summary = _first_value(_SUMMARY_RE, raw)
    decision_value = _first_value(_DECISION_RE, raw)
    decision = _decision(decision_value)
    confidence_value = _first_value(_CONFIDENCE_RE, raw)
    confidence, confidence_error = _confidence(confidence_value)

    errors: list[str] = []
    if summary is None:
        errors.append("缺少总结")
    if decision_value is None:
        errors.append("缺少开会判断")
    elif decision is None:
        errors.append("无法识别开会判断")
    if confidence_error is not None:
        errors.append(confidence_error)

    return ParsedResponse(
        summary=summary,
        decision=decision,
        confidence=confidence,
        format_error=bool(errors),
        errors=tuple(errors),
    )
