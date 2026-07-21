import json
import io
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError

from meeting_eval.llama_client import (
    GenerationConfig,
    LlamaClient,
    LlamaClientError,
)


class FakeLlamaHandler(BaseHTTPRequestHandler):
    response_text = "总结：讨论进度\n开会？：是\n置信度：88%"
    failures_remaining = 0
    received: list[dict[str, object]] = []

    def do_POST(self) -> None:
        length = int(self.headers["Content-Length"])
        payload = json.loads(self.rfile.read(length).decode("utf-8"))
        type(self).received.append(payload)
        if type(self).failures_remaining:
            type(self).failures_remaining -= 1
            self.send_response(503)
            self.end_headers()
            return
        body = json.dumps(
            {"choices": [{"message": {"content": type(self).response_text}}]},
            ensure_ascii=False,
        ).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, format: str, *args: object) -> None:
        return


class LlamaClientTests(unittest.TestCase):
    def setUp(self) -> None:
        FakeLlamaHandler.response_text = "总结：讨论进度\n开会？：是\n置信度：88%"
        FakeLlamaHandler.received = []
        FakeLlamaHandler.failures_remaining = 0
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), FakeLlamaHandler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base_url = f"http://127.0.0.1:{self.server.server_port}"
        self.generation = GenerationConfig(
            max_tokens=256,
            temperature=0.1,
            repeat_penalty=1.1,
            seed=42,
        )

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def test_chat_sends_utf8_openai_compatible_request(self) -> None:
        client = LlamaClient(self.base_url, timeout=2, retries=0, generation=self.generation)

        result = client.chat("分析这段中文文本")

        self.assertEqual(result, FakeLlamaHandler.response_text)
        payload = FakeLlamaHandler.received[0]
        self.assertEqual(payload["messages"][0]["role"], "user")
        self.assertEqual(payload["messages"][0]["content"], "分析这段中文文本")
        self.assertEqual(payload["temperature"], 0.1)
        self.assertEqual(payload["max_tokens"], 256)
        self.assertEqual(payload["repeat_penalty"], 1.1)
        self.assertFalse(payload["stream"])

    def test_retries_temporary_server_failure(self) -> None:
        FakeLlamaHandler.failures_remaining = 1
        client = LlamaClient(self.base_url, timeout=2, retries=1, generation=self.generation)

        result = client.chat("重试")

        self.assertEqual(result, FakeLlamaHandler.response_text)
        self.assertEqual(len(FakeLlamaHandler.received), 2)

    def test_closes_failed_http_response_before_retry(self) -> None:
        failed_body = io.BytesIO(b"temporarily unavailable")
        failure = HTTPError(self.base_url, 503, "unavailable", {}, failed_body)
        success = MagicMock()
        success.__enter__.return_value.read.return_value = json.dumps(
            {"choices": [{"message": {"content": FakeLlamaHandler.response_text}}]},
            ensure_ascii=False,
        ).encode("utf-8")
        client = LlamaClient(self.base_url, timeout=2, retries=1, generation=self.generation)

        with patch("meeting_eval.llama_client.urllib.request.urlopen", side_effect=[failure, success]):
            client.chat("重试并关闭失败响应")

        self.assertTrue(failed_body.closed)

    def test_rejects_non_loopback_endpoint(self) -> None:
        with self.assertRaisesRegex(LlamaClientError, "127.0.0.1"):
            LlamaClient(
                "http://192.168.1.20:8080",
                timeout=2,
                retries=0,
                generation=self.generation,
            )

    def test_rejects_malformed_model_response(self) -> None:
        FakeLlamaHandler.response_text = ""
        client = LlamaClient(self.base_url, timeout=2, retries=0, generation=self.generation)

        with self.assertRaisesRegex(LlamaClientError, "content"):
            client.chat("坏响应")

if __name__ == "__main__":
    unittest.main()
