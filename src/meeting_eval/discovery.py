from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path

from .domain import Sample


class TextReadError(ValueError):
    """Raised when an ASR text file cannot be read safely."""


@dataclass(frozen=True)
class DiscoveryIssue:
    code: str
    condition: str
    relative_path: str
    message: str


@dataclass(frozen=True)
class DecodedText:
    text: str
    encoding: str
    sha256: str


def _find_wav(txt_path: Path) -> Path | None:
    matches = [
        candidate
        for candidate in txt_path.parent.iterdir()
        if candidate.is_file()
        and candidate.suffix.casefold() == ".wav"
        and candidate.stem.casefold() == txt_path.stem.casefold()
    ]
    return min(matches, key=lambda path: path.name.casefold()) if matches else None


def discover_samples(
    data_root: Path,
    conditions: tuple[str, ...],
    require_wav: bool,
) -> tuple[list[Sample], list[DiscoveryIssue]]:
    root = data_root.expanduser().resolve()
    samples: list[Sample] = []
    issues: list[DiscoveryIssue] = []

    for condition in conditions:
        condition_dir = root / condition
        if not condition_dir.is_dir():
            issues.append(
                DiscoveryIssue(
                    code="missing_condition",
                    condition=condition,
                    relative_path=condition,
                    message=f"采集条件目录不存在：{condition}",
                )
            )
            continue

        txt_paths = sorted(
            (
                path
                for path in condition_dir.rglob("*")
                if path.is_file() and path.suffix.casefold() == ".txt"
            ),
            key=lambda path: path.relative_to(root).as_posix().casefold(),
        )
        for txt_path in txt_paths:
            relative_txt = txt_path.relative_to(root)
            wav_path = _find_wav(txt_path)
            relative_wav = wav_path.relative_to(root) if wav_path is not None else None
            if wav_path is None:
                issues.append(
                    DiscoveryIssue(
                        code="missing_wav",
                        condition=condition,
                        relative_path=relative_txt.as_posix(),
                        message=f"未找到同目录同名 WAV：{relative_txt.as_posix()}",
                    )
                )
                if require_wav:
                    continue
            samples.append(
                Sample(
                    condition=condition,
                    txt_path=txt_path,
                    relative_txt=relative_txt,
                    wav_path=wav_path,
                    relative_wav=relative_wav,
                )
            )

    return samples, issues


def read_asr_text(path: Path) -> DecodedText:
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise TextReadError(f"无法读取文本文件 {path}：{exc}") from exc

    encoding = "utf-8-sig" if raw.startswith(b"\xef\xbb\xbf") else "utf-8"
    try:
        text = raw.decode(encoding)
    except UnicodeDecodeError:
        encoding = "gb18030"
        try:
            text = raw.decode(encoding)
        except UnicodeDecodeError as exc:
            raise TextReadError(f"文本文件无法按 UTF-8 或 GB18030 解码：{path}") from exc

    text = text.strip()
    if not text:
        raise TextReadError(f"文本文件为空：{path}")
    return DecodedText(
        text=text,
        encoding=encoding,
        sha256=hashlib.sha256(raw).hexdigest(),
    )
