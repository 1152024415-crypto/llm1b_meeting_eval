import json
from pathlib import Path

from meeting_eval.config import AppConfig, load_config


VALID_RESPONSE = "总结：多人讨论项目进展和后续安排。\n开会？：是\n置信度：88%"


def make_project(root: Path, texts: dict[str, str] | None = None) -> tuple[Path, AppConfig]:
    texts = texts or {
        "2m": "甲：汇报一下进度。乙：下周完成。",
        "2madd12db": "甲：今天讨论方案。乙：我负责记录。",
        "5m": "甲：遗留问题还有两个。乙：会后跟进。",
        "5madd12db": "甲：大家看一下议程。乙：同意这个安排。",
    }
    for condition, text in texts.items():
        directory = root / "data" / condition
        directory.mkdir(parents=True, exist_ok=True)
        (directory / f"{condition}.txt").write_text(text, encoding="utf-8")
        (directory / f"{condition}.wav").write_bytes(b"RIFF")

    (root / "models").mkdir(parents=True, exist_ok=True)
    (root / "models/model.gguf").write_bytes(b"model")
    (root / "runtime/llama").mkdir(parents=True, exist_ok=True)
    (root / "runtime/llama/llama-server.exe").write_bytes(b"server")
    (root / "prompts").mkdir(parents=True, exist_ok=True)
    (root / "prompts/meeting_scene_v1.txt").write_text(
        "先独立总结，再判断是否正在开会。\n{{ASR_TEXT}}\n"
        "总结：\n开会？：\n置信度：",
        encoding="utf-8",
    )
    payload = {
        "schema_version": 1,
        "data_root": "data",
        "results_root": "results",
        "conditions": ["2m", "2madd12db", "5m", "5madd12db"],
        "model_path": "models/model.gguf",
        "server_path": "runtime/llama/llama-server.exe",
        "prompt_path": "prompts/meeting_scene_v1.txt",
        "generation": {
            "context_size": 4096,
            "max_tokens": 256,
            "temperature": 0.1,
            "repeat_penalty": 1.1,
            "seed": 42,
        },
        "network": {
            "request_timeout_seconds": 5,
            "request_retries": 1,
            "format_repair_attempts": 1,
            "server_start_timeout_seconds": 5,
            "server_port": 0,
        },
        "require_wav": False,
    }
    config_path = root / "config.json"
    config_path.write_text(json.dumps(payload), encoding="utf-8")
    return config_path, load_config(config_path)


class FakeClient:
    def __init__(self, responses: list[object] | None = None) -> None:
        self.responses = list(responses or [])
        self.prompts: list[str] = []

    def chat(self, prompt: str) -> str:
        self.prompts.append(prompt)
        response = self.responses.pop(0) if self.responses else VALID_RESPONSE
        if isinstance(response, BaseException):
            raise response
        return str(response)
