from __future__ import annotations

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from urllib.parse import urlsplit


class LlamaClientError(RuntimeError):
    """Raised when the local inference endpoint cannot return model text."""


@dataclass(frozen=True)
class GenerationConfig:
    max_tokens: int
    temperature: float
    repeat_penalty: float
    seed: int


class LlamaClient:
    def __init__(
        self,
        base_url: str,
        timeout: float,
        retries: int,
        generation: GenerationConfig,
    ) -> None:
        parsed = urlsplit(base_url)
        if parsed.scheme != "http" or parsed.hostname != "127.0.0.1":
            raise LlamaClientError("模型接口必须使用 http://127.0.0.1 本机地址")
        if timeout <= 0 or retries < 0:
            raise LlamaClientError("timeout 必须大于 0，retries 不能为负数")
        self._endpoint = base_url.rstrip("/") + "/v1/chat/completions"
        self._timeout = timeout
        self._retries = retries
        self._generation = generation

    def chat(self, prompt: str) -> str:
        payload = {
            "model": "local-model",
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": self._generation.max_tokens,
            "temperature": self._generation.temperature,
            "repeat_penalty": self._generation.repeat_penalty,
            "seed": self._generation.seed,
            "stream": False,
        }
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        request = urllib.request.Request(
            self._endpoint,
            data=body,
            headers={"Content-Type": "application/json; charset=utf-8"},
            method="POST",
        )

        response_payload: object | None = None
        last_error: BaseException | None = None
        for attempt in range(self._retries + 1):
            try:
                with urllib.request.urlopen(request, timeout=self._timeout) as response:
                    response_payload = json.loads(response.read().decode("utf-8"))
                break
            except urllib.error.HTTPError as exc:
                last_error = exc
                exc.close()
                retryable = exc.code == 429 or 500 <= exc.code < 600
                if not retryable or attempt >= self._retries:
                    raise LlamaClientError(f"本地模型接口返回 HTTP {exc.code}") from exc
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                last_error = exc
                if attempt >= self._retries:
                    raise LlamaClientError(f"无法访问本地模型接口：{exc}") from exc
            except (UnicodeError, json.JSONDecodeError) as exc:
                raise LlamaClientError("本地模型接口返回的 JSON 无效") from exc
            time.sleep(0.1 * (2**attempt))

        if response_payload is None:
            raise LlamaClientError(f"本地模型接口没有返回结果：{last_error}")
        try:
            content = response_payload["choices"][0]["message"]["content"]  # type: ignore[index]
        except (KeyError, IndexError, TypeError) as exc:
            raise LlamaClientError("本地模型响应缺少 choices[0].message.content") from exc
        if not isinstance(content, str) or not content.strip():
            raise LlamaClientError("本地模型响应的 content 为空或不是文本")
        return content.strip()
