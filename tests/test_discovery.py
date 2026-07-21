import tempfile
import unittest
from pathlib import Path

from meeting_eval.discovery import (
    TextReadError,
    discover_samples,
    read_asr_text,
)


class DiscoveryTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def write_text_bytes(self, relative: str, content: bytes) -> Path:
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return path

    def test_discover_pairs_and_sorts_case_insensitively(self) -> None:
        self.write_text_bytes("2m/b.txt", "第二条".encode("utf-8"))
        self.write_text_bytes("2m/a.TXT", "第一条".encode("utf-8"))
        self.write_text_bytes("2m/a.WAV", b"RIFF")

        samples, issues = discover_samples(self.root, ("2m",), require_wav=False)

        self.assertEqual(
            [sample.relative_txt.as_posix() for sample in samples],
            ["2m/a.TXT", "2m/b.txt"],
        )
        self.assertEqual(samples[0].relative_wav.as_posix(), "2m/a.WAV")
        self.assertTrue(any(issue.code == "missing_wav" for issue in issues))

    def test_preserves_configured_condition_order(self) -> None:
        self.write_text_bytes("5m/z.txt", b"z")
        self.write_text_bytes("2m/a.txt", b"a")

        samples, _ = discover_samples(self.root, ("5m", "2m"), require_wav=False)

        self.assertEqual([sample.condition for sample in samples], ["5m", "2m"])

    def test_reports_missing_condition_and_required_wav(self) -> None:
        self.write_text_bytes("2m/a.txt", b"a")

        samples, issues = discover_samples(
            self.root,
            ("2m", "missing"),
            require_wav=True,
        )

        self.assertEqual(len(samples), 0)
        self.assertEqual(
            {issue.code for issue in issues},
            {"missing_wav", "missing_condition"},
        )

    def test_reads_utf8_bom_utf8_and_gb18030(self) -> None:
        bom_path = self.write_text_bytes("bom.txt", b"\xef\xbb\xbf" + "会议".encode("utf-8"))
        utf8_path = self.write_text_bytes("utf8.txt", "项目进度".encode("utf-8"))
        gb_path = self.write_text_bytes("gb.txt", "任务分工".encode("gb18030"))

        self.assertEqual(read_asr_text(bom_path).encoding, "utf-8-sig")
        self.assertEqual(read_asr_text(bom_path).text, "会议")
        self.assertEqual(read_asr_text(utf8_path).encoding, "utf-8")
        self.assertEqual(read_asr_text(gb_path).encoding, "gb18030")
        self.assertEqual(read_asr_text(gb_path).text, "任务分工")
        self.assertEqual(len(read_asr_text(gb_path).sha256), 64)

    def test_rejects_empty_and_undecodable_text(self) -> None:
        empty_path = self.write_text_bytes("empty.txt", b" \r\n\t")
        bad_path = self.write_text_bytes("bad.txt", b"\x81")

        with self.assertRaisesRegex(TextReadError, "空"):
            read_asr_text(empty_path)
        with self.assertRaisesRegex(TextReadError, "解码"):
            read_asr_text(bad_path)


if __name__ == "__main__":
    unittest.main()
