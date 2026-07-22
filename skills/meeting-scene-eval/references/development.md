# 开发约定

## 何时读取

修改 Python 代码、配置、提示词、离线依赖、测试或发布版本时读取。

## 不需要读取的情况

黄区只运行现成离线包或只解释结果时不需要读取。

## 工作流

1. 先添加能表达需求的失败单元测试并确认失败原因正确。
2. 用最小 Python 改动实现；不要新增训练、云端 API 或 PowerShell 业务脚本。
3. 运行：

```bat
python scripts\test.py
python -m compileall -q src scripts tests
git diff --check
```

4. 修改提示词或实验定义时同步 `docs/SPEC.md`；修改运行步骤时同步离线包文档和本 Skill。
5. 更新依赖须固定官方 URL、版本、大小、许可证与 SHA-256，并实际重建、校验和端到端运行离线包。

## 当前模型发布基线

- 项目/离线包版本：`0.3.0`。
- 模型：`Qwen3.5-2B Q4_K_M`，固定文件名 `Qwen3.5-2B-Q4_K_M.gguf`。
- 官方权重：`Qwen/Qwen3.5-2B@15852e8c16360a2fea060d615a32b45270f8a8fc`；转换和量化使用 `llama.cpp b9637@aedb2a5e9ca3d4064148bbb919e0ddc0c1b70ab3`。
- 最终 GGUF：1,274,396,160 字节；SHA-256 `7217a0fc69ea4f201fd9abe05361ccfd4d7537cd5f1c605711cd6a6568902e8d`。
- llama.cpp 启动参数必须保留 `--reasoning off`，保证三行结果进入 `message.content`。
- 重建模型：`python scripts\build_qwen35_2b_model.py --cache-dir D:\proj\llm1b_meeting_eval-cache`。
- 重建离线包：`python scripts\prepare_offline.py --cache-dir D:\proj\llm1b_meeting_eval-cache --output-dir dist`。
- 黄区不得自行替换同名模型；模型哈希变化时必须作为新的实验版本处理。

## 不变量

保持 TXT-only 推理、三行输出、JSONL 逐条落盘、哈希审计、`--resume` 和错误不伪装为负例。数据、模型、运行时、结果和 ZIP 均由 `.gitignore` 排除。
