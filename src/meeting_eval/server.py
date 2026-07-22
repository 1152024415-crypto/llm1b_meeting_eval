from __future__ import annotations

import os
import socket
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from types import TracebackType


class LlamaServerError(RuntimeError):
    """Raised when llama-server cannot start or become healthy."""


def find_available_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


class LlamaServer:
    def __init__(
        self,
        executable: Path,
        model: Path,
        port: int,
        context_size: int,
        start_timeout: float,
        log_path: Path,
    ) -> None:
        self.executable = executable.resolve()
        self.model = model.resolve()
        self.port = port or find_available_port()
        self.context_size = context_size
        self.start_timeout = start_timeout
        self.log_path = log_path.resolve()
        self._process: subprocess.Popen[bytes] | None = None
        self._log_file = None

    @property
    def base_url(self) -> str:
        return f"http://127.0.0.1:{self.port}"

    @property
    def command(self) -> list[str]:
        return [
            str(self.executable),
            "--host",
            "127.0.0.1",
            "--port",
            str(self.port),
            "--model",
            str(self.model),
            "--ctx-size",
            str(self.context_size),
            "--reasoning",
            "off",
        ]

    def __enter__(self) -> "LlamaServer":
        if not self.executable.is_file():
            raise LlamaServerError(f"llama-server 不存在：{self.executable}")
        if not self.model.is_file():
            raise LlamaServerError(f"GGUF 模型不存在：{self.model}")
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        self._log_file = self.log_path.open("ab", buffering=0)
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if os.name == "nt" else 0
        try:
            self._process = subprocess.Popen(
                self.command,
                stdin=subprocess.DEVNULL,
                stdout=self._log_file,
                stderr=subprocess.STDOUT,
                creationflags=creationflags,
            )
            self._wait_until_healthy()
        except BaseException as exc:
            self.stop()
            if isinstance(exc, LlamaServerError):
                raise
            raise LlamaServerError(f"无法启动 llama-server：{exc}") from exc
        return self

    def _wait_until_healthy(self) -> None:
        deadline = time.monotonic() + self.start_timeout
        health_url = self.base_url + "/health"
        while time.monotonic() < deadline:
            if self._process is None:
                raise LlamaServerError("llama-server 进程没有创建")
            exit_code = self._process.poll()
            if exit_code is not None:
                raise LlamaServerError(
                    f"llama-server 提前退出，退出码 {exit_code}；日志：{self.log_path}"
                )
            try:
                with urllib.request.urlopen(health_url, timeout=1) as response:
                    if response.status == 200:
                        return
            except (urllib.error.URLError, TimeoutError, OSError):
                pass
            time.sleep(0.25)
        raise LlamaServerError(
            f"llama-server 在 {self.start_timeout:g} 秒内未就绪；日志：{self.log_path}"
        )

    def stop(self) -> None:
        process = self._process
        self._process = None
        if process is not None and process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
        if self._log_file is not None:
            self._log_file.close()
            self._log_file = None

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.stop()
