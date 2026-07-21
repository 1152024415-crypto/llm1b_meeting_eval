import tempfile
import unittest
from dataclasses import replace
from pathlib import Path

from meeting_eval.discovery import DiscoveryIssue
from meeting_eval.domain import MeetingDecision
from meeting_eval.report import (
    build_summary,
    write_errors,
    write_predictions_csv,
)
from tests.test_store import make_record


class ReportTests(unittest.TestCase):
    def test_summary_groups_conditions_and_uses_recognition_rate(self) -> None:
        yes = make_record()
        unknown = replace(
            make_record("2m/b.txt", "b"),
            relative_wav=None,
            decision=MeetingDecision.UNKNOWN,
            confidence=40.0,
            summary="线索不足",
        )
        no = replace(
            make_record("5m/c.txt", "c"),
            condition="5m",
            relative_wav="5m/c.wav",
            decision=MeetingDecision.NO,
            confidence=65.0,
        )

        report = build_summary([yes, unknown, no], [], ("2m", "5m"))

        self.assertIn("会议识别率", report)
        self.assertNotIn("| 准确率 |", report)
        self.assertIn("| 2m | 2 | 1 | 0 | 1 | 0 | 0 | 50.00% | 64.00 |", report)
        self.assertIn("| 5m | 1 | 0 | 1 | 0 | 0 | 0 | 0.00% | 65.00 |", report)
        self.assertIn("没有非会议对照样本", report)
        self.assertIn("置信度是模型未校准的自评值", report)

    def test_csv_is_excel_friendly_and_omits_raw_input(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "predictions.csv"
            write_predictions_csv([make_record()], path)

            raw = path.read_bytes()
            text = raw.decode("utf-8-sig")

        self.assertTrue(raw.startswith(b"\xef\xbb\xbf"))
        self.assertIn("2m/a.txt", text)
        self.assertNotIn("input_text", text)
        self.assertNotIn("D:\\", text)

    def test_error_log_contains_discovery_and_prediction_errors(self) -> None:
        issue = DiscoveryIssue(
            code="missing_wav",
            condition="2m",
            relative_path="2m/a.txt",
            message="缺少 WAV",
        )
        failed = replace(make_record(), status="error", error="请求失败")
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "errors.log"
            write_errors([failed], [issue], path)
            text = path.read_text(encoding="utf-8-sig")

        self.assertIn("missing_wav", text)
        self.assertIn("请求失败", text)


if __name__ == "__main__":
    unittest.main()
