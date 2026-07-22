# 第三方组件

离线包包含下列第三方组件；Git 仓库不提交其二进制文件或模型权重。

- Python 3.11.9 Windows embeddable package，Python Software Foundation License。许可证：https://docs.python.org/3/license.html
- llama.cpp b9637（提交 `aedb2a5e9ca3d4064148bbb919e0ddc0c1b70ab3`）Windows x64 CPU binaries，MIT License。包内副本：`licenses/llama.cpp-LICENSE.txt`；来源：https://github.com/ggml-org/llama.cpp/releases/tag/b9637
- Qwen3.5-2B，Apache License 2.0。官方权重：`Qwen/Qwen3.5-2B@15852e8c16360a2fea060d615a32b45270f8a8fc`；包内许可副本：`licenses/Qwen3.5-LICENSE.txt`。

项目使用上述 llama.cpp 提交将官方文本主干转换为 F16 GGUF，显式排除 MTP，再量化为 Q4_K_M。最终 `Qwen3.5-2B-Q4_K_M.gguf` 为 1,274,396,160 字节，SHA-256 是 `7217a0fc69ea4f201fd9abe05361ccfd4d7537cd5f1c605711cd6a6568902e8d`。

全部固定 URL、源文件大小与 SHA-256 见 [`scripts/dependencies.json`](../scripts/dependencies.json)。打包前会强制校验；制作出的离线包携带经校验的官方许可副本。
