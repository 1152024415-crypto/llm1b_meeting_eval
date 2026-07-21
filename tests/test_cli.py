import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from meeting_eval.cli import main
from meeting_eval.store import PredictionStore
from tests.helpers import make_project
from tests.test_store import make_record


class CliTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.config_path, self.config = make_project(self.root)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def test_validate_does_not_start_model_server(self) -> None:
        with patch("meeting_eval.server.LlamaServer.__enter__") as enter:
            exit_code = main(["--config", str(self.config_path), "validate"])

        self.assertEqual(exit_code, 0)
        enter.assert_not_called()

    def test_report_rebuilds_files_from_jsonl(self) -> None:
        run_dir = self.root / "results/run-existing"
        PredictionStore(run_dir / "predictions.jsonl").append(make_record())

        exit_code = main(
            [
                "--config",
                str(self.config_path),
                "report",
                "--run-dir",
                str(run_dir),
            ]
        )

        self.assertEqual(exit_code, 0)
        self.assertTrue((run_dir / "predictions.csv").exists())
        self.assertTrue((run_dir / "summary.md").exists())


if __name__ == "__main__":
    unittest.main()
