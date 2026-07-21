import tempfile
import unittest
from pathlib import Path

from meeting_eval.domain import MeetingDecision, PredictionRecord
from meeting_eval.store import PredictionStore


def make_record(
    relative_txt: str = "2m/a.txt",
    input_hash: str = "input-hash",
    status: str = "ok",
) -> PredictionRecord:
    return PredictionRecord(
        condition="2m",
        relative_txt=relative_txt,
        relative_wav="2m/a.wav",
        input_sha256=input_hash,
        input_chars=12,
        model_sha256="model-hash",
        prompt_sha256="prompt-hash",
        raw_response="总结：讨论进度\n开会？：是\n置信度：88%",
        repaired_response=None,
        summary="讨论进度",
        decision=MeetingDecision.YES,
        confidence=88.0,
        attempts=1,
        elapsed_seconds=0.5,
        status=status,
        error=None if status != "error" else "temporary failure",
        extra={"encoding": "utf-8"},
    )


class PredictionStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.path = Path(self.temp_dir.name) / "predictions.jsonl"

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_append_is_immediately_readable_and_round_trips(self) -> None:
        store = PredictionStore(self.path)

        store.append(make_record())

        self.assertTrue(self.path.exists())
        records = store.records()
        self.assertEqual(len(records), 1)
        self.assertEqual(records[0].decision, MeetingDecision.YES)
        self.assertEqual(records[0].extra["encoding"], "utf-8")

    def test_completed_keys_include_processed_but_not_error_records(self) -> None:
        store = PredictionStore(self.path)
        store.append(make_record())
        store.append(make_record("2m/b.txt", "other-hash", status="error"))

        keys = store.completed_keys()

        self.assertIn(
            ("2m", "2m/a.txt", "input-hash", "model-hash", "prompt-hash"),
            keys,
        )
        self.assertFalse(any(key[1] == "2m/b.txt" for key in keys))

    def test_ignores_only_truncated_last_line_and_records_warning(self) -> None:
        store = PredictionStore(self.path)
        store.append(make_record())
        with self.path.open("ab") as output:
            output.write(b'{"condition":"broken"')

        records = store.records()

        self.assertEqual(len(records), 1)
        self.assertTrue(any("末行" in warning for warning in store.warnings))


if __name__ == "__main__":
    unittest.main()
