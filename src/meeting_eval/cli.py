from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Sequence

from .config import ConfigError, load_config, validate_runtime_config
from .discovery import DiscoveryIssue, discover_samples
from .pipeline import PipelineError, run_with_local_server
from .prompting import PromptError, load_prompt_template
from .report import write_errors, write_predictions_csv, write_summary
from .server import LlamaServerError
from .store import PredictionStore, StoreError, current_records


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="meeting-eval",
        description="在 Windows CPU 上离线评测 ASR 文本的会议场景识别",
    )
    parser.add_argument("--config", type=Path, default=Path("config.json"))
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("validate", help="检查配置、运行时和数据目录，不启动模型")
    run = commands.add_parser("run", help="运行全部 TXT 推理")
    run.add_argument("--output-dir", type=Path)
    run.add_argument("--resume", action="store_true")
    report = commands.add_parser("report", help="从已有 JSONL 重建 CSV 和汇总")
    report.add_argument("--run-dir", type=Path, required=True)
    return parser


def _load_discovery_issues(run_dir: Path) -> list[DiscoveryIssue]:
    manifest_path = run_dir / "run_manifest.json"
    if not manifest_path.is_file():
        return []
    try:
        payload = json.loads(manifest_path.read_text(encoding="utf-8"))
        return [DiscoveryIssue(**item) for item in payload.get("discovery_issues", [])]
    except (OSError, UnicodeError, json.JSONDecodeError, TypeError):
        return []


def _validate(config_path: Path) -> int:
    config = load_config(config_path)
    errors = validate_runtime_config(config)
    if not errors:
        load_prompt_template(config.prompt_path)
        samples, issues = discover_samples(config.data_root, config.conditions, config.require_wav)
        if not samples:
            errors.append("没有发现可处理的 TXT 文件")
        for issue in issues:
            print(f"警告：{issue.message}")
    if errors:
        for error in errors:
            print(f"错误：{error}", file=sys.stderr)
        return 2
    print("检查通过：配置、运行时、模型、提示词和数据目录均可用。")
    return 0


def _report(config_path: Path, run_dir: Path) -> int:
    config = load_config(config_path)
    resolved = run_dir.resolve()
    store = PredictionStore(resolved / "predictions.jsonl")
    records = current_records(store.records())
    issues = _load_discovery_issues(resolved)
    write_predictions_csv(records, resolved / "predictions.csv")
    write_summary(records, issues, config.conditions, resolved / "summary.md")
    write_errors(records, issues, resolved / "errors.log")
    print(f"报告已生成：{resolved}")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    try:
        if args.command == "validate":
            return _validate(args.config)
        if args.command == "report":
            return _report(args.config, args.run_dir)

        config = load_config(args.config)
        errors = validate_runtime_config(config)
        if errors:
            for error in errors:
                print(f"错误：{error}", file=sys.stderr)
            return 2
        if args.resume and args.output_dir is None:
            print("错误：--resume 必须同时指定 --output-dir", file=sys.stderr)
            return 2
        output_dir = args.output_dir or (
            config.results_root / datetime.now().strftime("run-%Y%m%d-%H%M%S")
        )
        result = run_with_local_server(config, output_dir, resume=args.resume)
        print(
            f"完成：成功 {result.processed}，跳过 {result.skipped}，失败 {result.failed}。"
        )
        print(f"结果目录：{result.output_dir}")
        return 130 if result.interrupted else (1 if result.failed else 0)
    except (ConfigError, PromptError, PipelineError, LlamaServerError, StoreError) as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
