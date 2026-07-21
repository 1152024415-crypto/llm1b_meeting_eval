---
name: meeting-scene-eval
description: Use when operating, configuring, troubleshooting, changing, or interpreting the Windows offline meeting-scene evaluation project that runs a local Qwen GGUF model over ASR TXT files.
---

# Meeting Scene Eval

## 核心原则

只让本地模型读取 ASR TXT，先开放式推断现实场景，再独立判断是否开会。绝不把“真实数据全部是会议”、采集条件或候选类别泄露给模型；WAV 只供人工听取，不进入推理。

## 先判断任务，再读取一个 reference

| 当前任务 | 读取 |
| --- | --- |
| 放置、扫描、配对 TXT/WAV | [data-layout.md](references/data-layout.md) |
| 审核或修改提示词、输出约束 | [prompt-contract.md](references/prompt-contract.md) |
| 制作离线包、首次运行、续跑 | [inference-runbook.md](references/inference-runbook.md) |
| 查看 JSONL/CSV/汇总、解释指标 | [output-format.md](references/output-format.md) |
| 启动失败、缺文件、格式错误、速度慢 | [troubleshooting.md](references/troubleshooting.md) |
| 修改 Python、配置、测试或依赖 | [development.md](references/development.md) |

不要一次读取全部 reference。只有当前 reference 明确指向另一份时才继续。

## 快速决策

1. 用户只想运行：确认四个数据目录存在，双击 `run.bat`。
2. 用户在黄区且环境未知：使用完整离线 ZIP；不要建议 pip、Conda、CUDA 或联网下载。
3. 用户要续跑：复用原结果目录并同时传 `--resume`。
4. 用户要比较四组：称“会议识别率”，同时报告样本数和错误数。
5. 用户要改实验含义：先读 prompt contract 和 `docs/SPEC.md`，新建实验结果，不覆盖基线。

## 必须保持的边界

- 不训练、不微调、不调用云端 API。
- 不修改或上传真实 TXT/WAV。
- 没有负样本时，不能称“准确率”或推断误报能力。
- 置信度是未经校准的模型自评分。
- 优先 Python；不得增加 PowerShell 业务脚本。
- 代码变更先写失败测试，再运行完整测试套件。

## 常见错误

- 为让结果“更准”而告诉模型所有样本是会议：这会破坏评测。
- 把缺 WAV 当成不能推理：默认 TXT 仍可处理，WAV 只做配对提示。
- 新运行指向旧目录却不加 `--resume`：程序会拒绝，避免覆盖。
- 只比较平均置信度：必须同时看“是/否/无法判断/错误”计数。

