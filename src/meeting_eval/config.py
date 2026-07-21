from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


class ConfigError(ValueError):
    """Raised when config.json does not satisfy schema version 1."""


@dataclass(frozen=True)
class AppConfig:
    project_root: Path
    data_root: Path
    results_root: Path
    conditions: tuple[str, ...]
    model_path: Path
    server_path: Path
    prompt_path: Path
    context_size: int
    max_tokens: int
    temperature: float
    repeat_penalty: float
    seed: int
    request_timeout_seconds: float
    request_retries: int
    format_repair_attempts: int
    server_start_timeout_seconds: float
    server_port: int
    require_wav: bool


def _mapping(value: Any, name: str) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ConfigError(f"{name} 必须是 JSON 对象")
    return value


def _required(mapping: dict[str, Any], key: str) -> Any:
    if key not in mapping:
        raise ConfigError(f"缺少必填配置：{key}")
    return mapping[key]


def _integer(mapping: dict[str, Any], key: str, minimum: int, maximum: int | None = None) -> int:
    value = _required(mapping, key)
    if isinstance(value, bool) or not isinstance(value, int):
        raise ConfigError(f"{key} 必须是整数")
    if value < minimum or (maximum is not None and value > maximum):
        upper = f" 到 {maximum}" if maximum is not None else " 以上"
        raise ConfigError(f"{key} 必须在 {minimum}{upper}")
    return value


def _number(mapping: dict[str, Any], key: str, minimum: float, maximum: float | None = None) -> float:
    value = _required(mapping, key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ConfigError(f"{key} 必须是数字")
    number = float(value)
    if number < minimum or (maximum is not None and number > maximum):
        upper = f" 到 {maximum}" if maximum is not None else " 以上"
        raise ConfigError(f"{key} 必须在 {minimum}{upper}")
    return number


def _path(root: Path, mapping: dict[str, Any], key: str) -> Path:
    value = _required(mapping, key)
    if not isinstance(value, str) or not value.strip():
        raise ConfigError(f"{key} 必须是非空路径字符串")
    path = Path(value).expanduser()
    return (path if path.is_absolute() else root / path).resolve()


def load_config(path: Path) -> AppConfig:
    config_path = path.expanduser().resolve()
    try:
        payload = json.loads(config_path.read_text(encoding="utf-8-sig"))
    except FileNotFoundError as exc:
        raise ConfigError(f"配置文件不存在：{config_path}") from exc
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ConfigError(f"无法读取配置文件 {config_path}：{exc}") from exc

    root_payload = _mapping(payload, "配置根节点")
    if _required(root_payload, "schema_version") != 1:
        raise ConfigError("仅支持 schema_version=1")

    raw_conditions = _required(root_payload, "conditions")
    if not isinstance(raw_conditions, list) or not raw_conditions:
        raise ConfigError("conditions 必须是非空字符串数组")
    if any(not isinstance(item, str) or not item.strip() for item in raw_conditions):
        raise ConfigError("conditions 每项都必须是非空字符串")
    conditions = tuple(item.strip() for item in raw_conditions)
    if len(set(conditions)) != len(conditions):
        raise ConfigError("conditions 不能包含重复项")

    generation = _mapping(_required(root_payload, "generation"), "generation")
    network = _mapping(_required(root_payload, "network"), "network")
    context_size = _integer(generation, "context_size", 512)
    max_tokens = _integer(generation, "max_tokens", 1)
    if max_tokens >= context_size:
        raise ConfigError("max_tokens 必须小于 context_size")

    require_wav = _required(root_payload, "require_wav")
    if not isinstance(require_wav, bool):
        raise ConfigError("require_wav 必须是布尔值")

    project_root = config_path.parent
    return AppConfig(
        project_root=project_root,
        data_root=_path(project_root, root_payload, "data_root"),
        results_root=_path(project_root, root_payload, "results_root"),
        conditions=conditions,
        model_path=_path(project_root, root_payload, "model_path"),
        server_path=_path(project_root, root_payload, "server_path"),
        prompt_path=_path(project_root, root_payload, "prompt_path"),
        context_size=context_size,
        max_tokens=max_tokens,
        temperature=_number(generation, "temperature", 0.0, 2.0),
        repeat_penalty=_number(generation, "repeat_penalty", 0.0, 2.0),
        seed=_integer(generation, "seed", -2_147_483_648, 2_147_483_647),
        request_timeout_seconds=_number(network, "request_timeout_seconds", 0.1),
        request_retries=_integer(network, "request_retries", 0, 10),
        format_repair_attempts=_integer(network, "format_repair_attempts", 0, 3),
        server_start_timeout_seconds=_number(network, "server_start_timeout_seconds", 0.1),
        server_port=_integer(network, "server_port", 0, 65535),
        require_wav=require_wav,
    )


def validate_runtime_config(config: AppConfig, require_data: bool = True) -> list[str]:
    errors: list[str] = []
    if require_data and not config.data_root.is_dir():
        errors.append(f"数据目录不存在：{config.data_root}")
    if not config.model_path.is_file():
        errors.append(f"模型文件不存在：{config.model_path}")
    if not config.server_path.is_file():
        errors.append(f"推理程序不存在：{config.server_path}")
    if not config.prompt_path.is_file():
        errors.append(f"提示词文件不存在：{config.prompt_path}")
    return errors
