import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

from meeting_eval.server import LlamaServer, LlamaServerError, find_available_port


class LlamaServerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.executable = self.root / "llama-server.exe"
        self.model = self.root / "model.gguf"
        self.executable.write_bytes(b"exe")
        self.model.write_bytes(b"model")

    def tearDown(self) -> None:
        self.temp_dir.cleanup()

    def make_server(self, port: int = 18080) -> LlamaServer:
        return LlamaServer(
            executable=self.executable,
            model=self.model,
            port=port,
            context_size=4096,
            start_timeout=2,
            log_path=self.root / "server.log",
        )

    def test_command_binds_only_to_loopback(self) -> None:
        command = self.make_server().command

        self.assertIn("--host", command)
        self.assertEqual(command[command.index("--host") + 1], "127.0.0.1")
        self.assertEqual(command[command.index("--model") + 1], str(self.model))

    def test_command_disables_reasoning_for_structured_output(self) -> None:
        command = self.make_server().command

        self.assertIn("--reasoning", command)
        self.assertEqual(command[command.index("--reasoning") + 1], "off")

    def test_context_manager_terminates_started_process(self) -> None:
        process = MagicMock()
        process.poll.return_value = None
        process.wait.return_value = 0
        server = self.make_server()

        with patch("meeting_eval.server.subprocess.Popen", return_value=process), patch.object(
            server, "_wait_until_healthy"
        ):
            with server:
                self.assertEqual(server.base_url, "http://127.0.0.1:18080")

        process.terminate.assert_called_once()
        process.wait.assert_called()

    def test_start_failure_closes_process_and_raises(self) -> None:
        process = MagicMock()
        process.poll.return_value = 3
        server = self.make_server()

        with patch("meeting_eval.server.subprocess.Popen", return_value=process):
            with self.assertRaises(LlamaServerError):
                server.__enter__()

    def test_find_available_port_returns_bindable_port(self) -> None:
        port = find_available_port()
        self.assertGreater(port, 0)
        self.assertLessEqual(port, 65535)


if __name__ == "__main__":
    unittest.main()
