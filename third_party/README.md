# 第三方组件

离线包下载并包含以下第三方组件；Git 仓库本身不提交其二进制文件或模型权重。

- Python 3.11.9 Windows embeddable package，采用 Python Software Foundation License。许可证：https://docs.python.org/3/license.html
- llama.cpp b9637 Windows x64 CPU binaries，采用 MIT License。离线包内副本：`licenses/llama.cpp-LICENSE.txt`；官方来源：https://github.com/ggml-org/llama.cpp/blob/master/LICENSE
- Qwen3.5-0.8B-GGUF BF16，采用 Apache License 2.0。离线包内副本：`licenses/Qwen3.5-LICENSE.txt`；模型转换来源：https://huggingface.co/ggml-org/Qwen3.5-0.8B-GGUF；官方许可证：https://huggingface.co/Qwen/Qwen3.5-0.8B/blob/main/LICENSE

精确下载地址、文件大小和 SHA-256 见 [`scripts/dependencies.json`](../scripts/dependencies.json)。打包脚本会在组装前强制校验每个下载文件；仓库源码不重复保存第三方许可全文，制作出的离线包会携带校验后的官方许可副本。
