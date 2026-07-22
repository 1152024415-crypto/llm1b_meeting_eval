import json
import tempfile
import unittest
from pathlib import Path

from meeting_eval.config import ConfigError, load_config, validate_runtime_config


def valid_payload() -> dict[str, object]:
    return {
        "schema_version": 1,
        "data_root": "data",
        "results_root": "results",
        "conditions": ["2m", "2madd12db", "5m", "5madd12db"],
        "model_path": "models/qwen.gguf",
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
            "request_timeout_seconds": 120,
            "request_retries": 2,
            "format_repair_attempts": 1,
            "server_start_timeout_seconds": 120,
            "server_port": 0,
        },
        "require_wav": False,
    }


class ConfigTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def write_config(self, payload: dict[str, object]) -> Path:
        path = self.root / "config.json"
        path.write_text(json.dumps(payload), encoding="utf-8")
        return path

    def test_load_resolves_paths_and_conditions(self) -> None:
        config = load_config(self.write_config(valid_payload()))

        self.assertEqual(
            config.conditions,
            ("2m", "2madd12db", "5m", "5madd12db"),
        )
        self.assertEqual(config.project_root, self.root.resolve())
        self.assertEqual(config.data_root, (self.root / "data").resolve())
        self.assertEqual(config.results_root, (self.root / "results").resolve())
        self.assertEqual(config.model_path, (self.root / "models/qwen.gguf").resolve())
        self.assertEqual(config.context_size, 4096)
        self.assertEqual(config.temperature, 0.1)
        self.assertEqual(config.repeat_penalty, 1.1)
        self.assertEqual(config.server_port, 0)
        self.assertFalse(config.require_wav)

    def test_example_config_uses_full_qwen35_bf16_model(self) -> None:
        project_root = Path(__file__).resolve().parents[1]
        payload = json.loads(
            (project_root / "config.example.json").read_text(encoding="utf-8")
        )

        self.assertEqual(
            payload["model_path"],
            "models/Qwen3.5-0.8B-BF16.gguf",
        )

    def test_rejects_unsupported_schema(self) -> None:
        payload = valid_payload()
        payload["schema_version"] = 2

        with self.assertRaisesRegex(ConfigError, "schema_version"):
            load_config(self.write_config(payload))

    def test_rejects_missing_required_key(self) -> None:
        payload = valid_payload()
        del payload["data_root"]

        with self.assertRaisesRegex(ConfigError, "data_root"):
            load_config(self.write_config(payload))

    def test_rejects_invalid_ranges_and_duplicate_conditions(self) -> None:
        payload = valid_payload()
        payload["conditions"] = ["2m", "2m"]
        payload["generation"] = {
            "context_size": 0,
            "max_tokens": 256,
            "temperature": 0.1,
            "seed": 42,
        }

        with self.assertRaises(ConfigError):
            load_config(self.write_config(payload))

    def test_validate_runtime_reports_missing_paths(self) -> None:
        config = load_config(self.write_config(valid_payload()))

        errors = validate_runtime_config(config)

        self.assertTrue(any("数据目录" in error for error in errors))
        self.assertTrue(any("模型文件" in error for error in errors))
        self.assertTrue(any("推理程序" in error for error in errors))
        self.assertTrue(any("提示词" in error for error in errors))

    def test_validate_can_skip_data_requirement(self) -> None:
        payload = valid_payload()
        config = load_config(self.write_config(payload))
        config.model_path.parent.mkdir(parents=True)
        config.model_path.write_bytes(b"model")
        config.server_path.parent.mkdir(parents=True)
        config.server_path.write_bytes(b"server")
        config.prompt_path.parent.mkdir(parents=True)
        config.prompt_path.write_text("prompt", encoding="utf-8")

        errors = validate_runtime_config(config, require_data=False)

        self.assertEqual(errors, [])


if __name__ == "__main__":
    unittest.main()
