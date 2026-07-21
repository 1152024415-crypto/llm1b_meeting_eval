# 故障排查

## 何时读取

出现离线包校验失败、未发现 TXT、缺 WAV、模型服务超时、格式错误、运行缓慢或续跑异常时读取。

## 不需要读取的情况

正常运行或只讨论实验指标时不需要读取。

## 从最小检查开始

1. 运行 `runtime\python\python.exe scripts\verify_bundle.py --bundle-root . --smoke-test`。
2. 运行 `runtime\python\python.exe -m meeting_eval --config config.json validate`。
3. 查看当前结果目录的 `errors.log` 和 `llama-server.log`。

## 对照表

| 现象 | 检查 |
| --- | --- |
| 未发现 TXT | 四个条件目录、扩展名、`data_root` |
| 缺 WAV 警告 | 同目录同名；默认不影响 TXT 推理 |
| SHA-256 失败 | ZIP 损坏或被修改，重新搬运，不替换单个 DLL |
| 服务启动超时 | 模型/EXE 路径、杀毒拦截、磁盘和内存、`llama-server.log` |
| 输出格式错误 | 保留原始回复，检查提示词和 `max_tokens`，不要人工伪造“是” |
| CPU 很慢 | 属正常现象；只运行一个实例，关闭高占用程序 |
| 已有结果被拒绝 | 明确使用原目录和 `--resume`，或换新目录 |

不要为排障上传真实 TXT/WAV。需要复现时构造不含敏感信息的约 10 句测试对话。

