# 第三方组件

离线包下载并包含以下第三方组件；Git 仓库本身不提交其二进制文件或模型权重。

- Python 3.11.9 Windows embeddable package，采用 Python Software Foundation License。许可证：https://docs.python.org/3/license.html
- llama.cpp b9637 Windows x64 CPU binaries，采用 MIT License。许可证：https://github.com/ggml-org/llama.cpp/blob/master/LICENSE
- Qwen2.5-1.5B-Instruct-GGUF Q4_K_M，采用 Apache License 2.0。许可证：https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/blob/main/LICENSE

精确下载地址、文件大小和 SHA-256 见 [`scripts/dependencies.json`](../scripts/dependencies.json)。打包脚本会在组装前强制校验每个下载文件。
