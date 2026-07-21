from __future__ import annotations

import hashlib
import json
import platform
import subprocess
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Protocol

from . import __version__
from .config import AppConfig
from .discovery import DiscoveryIssue, TextReadError, discover_samples, read_asr_text
from .domain import PredictionRecord
from .llama_client import GenerationConfig, LlamaClient
from .prompting import (
    load_prompt_template,
    render_format_repair,
    render_prompt,
)
from .report import write_errors, write_predictions_csv, write_summary
from .response_parser import parse_response
from .server import LlamaServer
from .store import PredictionStore, current_records


class PipelineError(RuntimeError):
    """Raised when a batch run cannot be started safely."""


class ChatClient(Protocol):
    def chat(self, prompt: str) -> str: ...


@dataclass(frozen=True)
class RunResult:
    output_dir: Path
    processed: int
    skipped: int
    failed: int
    interrupted: bool


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        while chunk := source.read(4 * 1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def _portable_path(path: Path, root: Path) -> str:
    try:
        return path.relative_to(root).as_posix()
    except ValueError:
        return path.name


def _git_commit(project_root: Path) -> str | None:
    try:
        completed = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=project_root,
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return completed.stdout.strip() or None


def build_manifest(config: AppConfig, prompt_hash: str, model_hash: str) -> dict[str, object]:
    reproducible_config = {
        "conditions": list(config.conditions),
        "context_size": config.context_size,
        "max_tokens": config.max_tokens,
        "temperature": config.temperature,
        "repeat_penalty": config.repeat_penalty,
        "seed": config.seed,
        "request_timeout_seconds": config.request_timeout_seconds,
        "request_retries": config.request_retries,
        "format_repair_attempts": config.format_repair_attempts,
        "require_wav": config.require_wav,
    }
    config_hash = hashlib.sha256(
        json.dumps(reproducible_config, sort_keys=True, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    return {
        "schema_version": 1,
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "project_version": __version__,
        "git_commit": _git_commit(config.project_root),
        "python_version": platform.python_version(),
        "platform": platform.platform(),
        "conditions": list(config.conditions),
        "model_file": _portable_path(config.model_path, config.project_root),
        "model_sha256": model_hash,
        "prompt_file": _portable_path(config.prompt_path, config.project_root),
        "prompt_sha256": prompt_hash,
        "config_sha256": config_hash,
        "generation": reproducible_config,
    }


def _write_manifest(path: Path, manifest: dict[str, object]) -> None:
    path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def _error_record(
    sample,
    input_hash: str,
    model_hash: str,
    prompt_hash: str,
    elapsed: float,
    error: Exception,
    attempts: int,
) -> PredictionRecord:
    return PredictionRecord(
        condition=sample.condition,
        relative_txt=sample.relative_txt.as_posix(),
        relative_wav=sample.relative_wav.as_posix() if sample.relative_wav else None,
        input_sha256=input_hash,
        input_chars=0,
        model_sha256=model_hash,
        prompt_sha256=prompt_hash,
        raw_response=None,
        repaired_response=None,
        summary=None,
        decision=None,
        confidence=None,
        attempts=attempts,
        elapsed_seconds=elapsed,
        status="error",
        error=str(error),
    )


def run_pipeline(
    config: AppConfig,
    client: ChatClient,
    output_dir: Path,
    resume: bool = False,
) -> RunResult:
    run_dir = output_dir.resolve()
    run_dir.mkdir(parents=True, exist_ok=True)
    store = PredictionStore(run_dir / "predictions.jsonl")
    if store.path.exists() and store.path.stat().st_size and not resume:
        raise PipelineError(f"结果文件已存在；如需续跑请使用 --resume：{store.path}")

    template = load_prompt_template(config.prompt_path)
    prompt_hash = sha256_file(config.prompt_path)
    model_hash = sha256_file(config.model_path)
    manifest = build_manifest(config, prompt_hash, model_hash)
    _write_manifest(run_dir / "run_manifest.json", manifest)

    samples, issues = discover_samples(
        config.data_root,
        config.conditions,
        config.require_wav,
    )
    completed = store.completed_keys() if resume else set()
    processed = 0
    skipped = 0
    failed = 0
    interrupted = False

    try:
        for sample in samples:
            started = time.monotonic()
            try:
                decoded = read_asr_text(sample.txt_path)
            except TextReadError as exc:
                try:
                    input_hash = sha256_file(sample.txt_path)
                except OSError:
                    input_hash = "unavailable"
                store.append(
                    _error_record(
                        sample,
                        input_hash,
                        model_hash,
                        prompt_hash,
                        time.monotonic() - started,
                        exc,
                        0,
                    )
                )
                failed += 1
                continue

            completion_key = (
                sample.condition,
                sample.relative_txt.as_posix(),
                decoded.sha256,
                model_hash,
                prompt_hash,
            )
            if completion_key in completed:
                skipped += 1
                continue

            raw_response: str | None = None
            repaired_response: str | None = None
            attempts = 0
            try:
                attempts += 1
                raw_response = client.chat(render_prompt(template, decoded.text))
                parsed = parse_response(raw_response)
                for _ in range(config.format_repair_attempts):
                    if not parsed.format_error:
                        break
                    attempts += 1
                    repaired_response = client.chat(render_format_repair(raw_response))
                    parsed = parse_response(repaired_response)
                status = "format_error" if parsed.format_error else "ok"
                error = "; ".join(parsed.errors) if parsed.errors else None
                record = PredictionRecord(
                    condition=sample.condition,
                    relative_txt=sample.relative_txt.as_posix(),
                    relative_wav=(
                        sample.relative_wav.as_posix() if sample.relative_wav else None
                    ),
                    input_sha256=decoded.sha256,
                    input_chars=len(decoded.text),
                    model_sha256=model_hash,
                    prompt_sha256=prompt_hash,
                    raw_response=raw_response,
                    repaired_response=repaired_response,
                    summary=parsed.summary,
                    decision=parsed.decision,
                    confidence=parsed.confidence,
                    attempts=attempts,
                    elapsed_seconds=time.monotonic() - started,
                    status=status,
                    error=error,
                    extra={"encoding": decoded.encoding},
                )
                store.append(record)
                completed.add(completion_key)
                processed += 1
            except KeyboardInterrupt:
                interrupted = True
                break
            except Exception as exc:
                store.append(
                    _error_record(
                        sample,
                        decoded.sha256,
                        model_hash,
                        prompt_hash,
                        time.monotonic() - started,
                        exc,
                        attempts,
                    )
                )
                failed += 1
    except KeyboardInterrupt:
        interrupted = True
    finally:
        records = current_records(store.records())
        write_predictions_csv(records, run_dir / "predictions.csv")
        write_summary(records, issues, config.conditions, run_dir / "summary.md")
        write_errors(records, issues, run_dir / "errors.log")
        manifest.update(
            {
                "finished_at_utc": datetime.now(timezone.utc).isoformat(),
                "processed": processed,
                "skipped": skipped,
                "failed": failed,
                "interrupted": interrupted,
                "discovery_issues": [asdict(issue) for issue in issues],
            }
        )
        _write_manifest(run_dir / "run_manifest.json", manifest)

    return RunResult(run_dir, processed, skipped, failed, interrupted)


def run_with_local_server(
    config: AppConfig,
    output_dir: Path,
    resume: bool = False,
) -> RunResult:
    server = LlamaServer(
        executable=config.server_path,
        model=config.model_path,
        port=config.server_port,
        context_size=config.context_size,
        start_timeout=config.server_start_timeout_seconds,
        log_path=output_dir / "llama-server.log",
    )
    generation = GenerationConfig(
        max_tokens=config.max_tokens,
        temperature=config.temperature,
        repeat_penalty=config.repeat_penalty,
        seed=config.seed,
    )
    with server:
        client = LlamaClient(
            server.base_url,
            timeout=config.request_timeout_seconds,
            retries=config.request_retries,
            generation=generation,
        )
        return run_pipeline(config, client, output_dir, resume=resume)
