import json
import tempfile
import unittest
from pathlib import Path

from meeting_eval.pipeline import run_pipeline
from meeting_eval.store import PredictionStore
from tests.helpers import FakeClient, VALID_RESPONSE, make_project


class PipelineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        _, self.config = make_project(self.root)
        self.output_dir = self.root / "results" / "run-test"

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_processes_four_conditions_and_writes_complete_result_set(self) -> None:
        client = FakeClient()

        result = run_pipeline(self.config, client, self.output_dir)

        self.assertEqual(result.processed, 4)
        self.assertEqual(result.skipped, 0)
        self.assertEqual(result.failed, 0)
        self.assertFalse(result.interrupted)
        self.assertEqual(len(client.prompts), 4)
        for name in (
            "predictions.jsonl",
            "predictions.csv",
            "summary.md",
            "run_manifest.json",
            "errors.log",
        ):
            self.assertTrue((self.output_dir / name).exists(), name)
        manifest = json.loads((self.output_dir / "run_manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["conditions"], list(self.config.conditions))
        self.assertEqual(len(manifest["model_sha256"]), 64)

    def test_repairs_format_once_without_reprocessing_on_resume(self) -> None:
        client = FakeClient(["这是一次讨论，八成可信", VALID_RESPONSE])

        first = run_pipeline(self.config, client, self.output_dir)
        records = PredictionStore(self.output_dir / "predictions.jsonl").records()

        self.assertEqual(first.processed, 4)
        self.assertEqual(records[0].attempts, 2)
        self.assertEqual(records[0].raw_response, "这是一次讨论，八成可信")
        self.assertEqual(records[0].repaired_response, VALID_RESPONSE)
        self.assertIn("不得重新判断", client.prompts[1])

        resume_client = FakeClient()
        resumed = run_pipeline(self.config, resume_client, self.output_dir, resume=True)
        self.assertEqual(resumed.processed, 0)
        self.assertEqual(resumed.skipped, 4)
        self.assertEqual(resume_client.prompts, [])

    def test_single_model_failure_is_recorded_and_later_files_continue(self) -> None:
        client = FakeClient([RuntimeError("local failure"), VALID_RESPONSE, VALID_RESPONSE, VALID_RESPONSE])

        result = run_pipeline(self.config, client, self.output_dir)
        records = PredictionStore(self.output_dir / "predictions.jsonl").records()

        self.assertEqual(result.processed, 3)
        self.assertEqual(result.failed, 1)
        self.assertEqual(len(records), 4)
        self.assertEqual(records[0].status, "error")
        self.assertIn("local failure", records[0].error)
        self.assertEqual(records[-1].status, "ok")

    def test_resume_retries_failure_without_double_counting_reports(self) -> None:
        first_client = FakeClient(
            [RuntimeError("temporary"), VALID_RESPONSE, VALID_RESPONSE, VALID_RESPONSE]
        )
        run_pipeline(self.config, first_client, self.output_dir)

        resumed = run_pipeline(self.config, FakeClient(), self.output_dir, resume=True)

        self.assertEqual(resumed.processed, 1)
        self.assertEqual(resumed.skipped, 3)
        history = PredictionStore(self.output_dir / "predictions.jsonl").records()
        self.assertEqual(len(history), 5)
        csv_lines = (self.output_dir / "predictions.csv").read_text(
            encoding="utf-8-sig"
        ).splitlines()
        self.assertEqual(len(csv_lines), 5)
        summary = (self.output_dir / "summary.md").read_text(encoding="utf-8")
        self.assertIn("| 总体 | 4 |", summary)

    def test_jsonl_does_not_duplicate_input_text(self) -> None:
        secret = "仅存在于输入文件中的敏感句子"
        (self.root / "data/2m/2m.txt").write_text(secret, encoding="utf-8")

        run_pipeline(self.config, FakeClient(), self.output_dir)

        jsonl = (self.output_dir / "predictions.jsonl").read_text(encoding="utf-8")
        self.assertNotIn(secret, jsonl)


if __name__ == "__main__":
    unittest.main()
