import unittest

from meeting_eval.domain import MeetingDecision
from meeting_eval.response_parser import parse_response


class ResponseParserTests(unittest.TestCase):
    def test_parses_required_shape(self) -> None:
        parsed = parse_response(
            "总结：多人正在讨论项目进度。\n开会？：是\n置信度：87%"
        )

        self.assertEqual(parsed.summary, "多人正在讨论项目进度。")
        self.assertEqual(parsed.decision, MeetingDecision.YES)
        self.assertEqual(parsed.confidence, 87.0)
        self.assertFalse(parsed.format_error)
        self.assertEqual(parsed.errors, ())

    def test_accepts_ascii_punctuation_unknown_and_fraction(self) -> None:
        parsed = parse_response(
            "总结: 线索不足\n开会?: 无法判断\n置信度: 0.42"
        )

        self.assertEqual(parsed.decision, MeetingDecision.UNKNOWN)
        self.assertEqual(parsed.confidence, 42.0)
        self.assertFalse(parsed.format_error)

    def test_normalizes_clear_no_decision(self) -> None:
        parsed = parse_response(
            "总结：像日常闲聊\n开会？：不是\n置信度：65"
        )

        self.assertEqual(parsed.decision, MeetingDecision.NO)
        self.assertEqual(parsed.confidence, 65.0)

    def test_marks_missing_and_invalid_fields_without_guessing(self) -> None:
        parsed = parse_response("这是一个会议。\n置信度：120%")

        self.assertIsNone(parsed.summary)
        self.assertIsNone(parsed.decision)
        self.assertIsNone(parsed.confidence)
        self.assertTrue(parsed.format_error)
        self.assertIn("缺少总结", parsed.errors)
        self.assertIn("缺少开会判断", parsed.errors)
        self.assertIn("置信度超出 0-100", parsed.errors)

    def test_does_not_treat_ambiguous_decision_as_yes(self) -> None:
        parsed = parse_response(
            "总结：可能在讨论事情\n开会？：也许吧\n置信度：50%"
        )

        self.assertIsNone(parsed.decision)
        self.assertTrue(parsed.format_error)
        self.assertIn("无法识别开会判断", parsed.errors)


if __name__ == "__main__":
    unittest.main()
