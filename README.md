# llm1b_meeting_eval

在 Windows CPU 上离线运行 `Qwen3.5-2B Q4_K_M`，只读取 ASR 生成的 TXT，判断对话最可能发生的现实场景、是否正在开会以及模型自报置信度。项目不训练模型，也不读取 WAV 内容；WAV 只用于人工核对和样本配对。

## 黄区最短路径

1. 从 [GitHub v0.3.0 Release](https://github.com/1152024415-crypto/llm1b_meeting_eval/releases/tag/v0.3.0) 下载 `llm1b_meeting_eval-offline-0.3.0.zip` 和同名 `.sha256`。
2. 校验 ZIP 后解压，把 TXT/WAV 放入 `data\2m`、`data\2madd12db`、`data\5m`、`data\5madd12db`。
3. 双击 `run.bat`。

程序会自动启动包内 `llama-server.exe`，逐个推理 TXT，并把结果保存到 `results\run-日期时间`。黄区不需要联网，也不需要安装 Python、Git、pip、Conda、CUDA 或 PowerShell 脚本。

## 先看哪份文档

- 要了解任务边界、提示词和判断规则：[`docs/SPEC.md`](docs/SPEC.md)
- 要下载、重建、校验或搬运离线包：[`docs/OFFLINE_PACKAGE.md`](docs/OFFLINE_PACKAGE.md)
- 要运行、续跑或解释结果：[`docs/RESULT_GUIDE.md`](docs/RESULT_GUIDE.md)
- 让黄区内部 AI 协助操作：先让它读取 [`AGENTS.md`](AGENTS.md)，再按任务读取项目内 Skill。
- 维护代码和运行测试：[`skills/meeting-scene-eval/references/development.md`](skills/meeting-scene-eval/references/development.md)

## 评测边界

当前真实数据全部来自会议，没有负样本，因此汇总值是“会议识别率”，不能称为准确率，也不能衡量误报率或通用场景分类能力。置信度是小模型输出的未经校准自评分，只适合同模型、同提示词、同参数下的描述性比较。

提示词要求模型先做开放式场景总结，再判断是否开会；它不会告诉模型数据多数或全部属于会议，也不提供候选场景列表。默认输出契约是：

```text
总结：<最可能场景和文本证据>
开会？：<是 / 否 / 无法判断>
置信度：<0-100%>
```

## 数据安全

- 数据目录已被 Git 忽略；不要提交、上传或复制真实 TXT/WAV 到仓库。
- 程序向本机回环地址上的推理服务发送文本，不访问云端接口。
- `predictions.jsonl` 保存模型原始回复和输入哈希，但不复制 ASR 原文。

## 当前发布

默认模型来自 Qwen 官方 `Qwen/Qwen3.5-2B` 固定提交，经 llama.cpp b9637 转换文本主干并量化为 Q4_K_M。GGUF 为 1,274,396,160 字节（约 1.19 GiB），SHA-256 是 `7217a0fc69ea4f201fd9abe05361ccfd4d7537cd5f1c605711cd6a6568902e8d`。完整来源与构建参数见 `scripts/dependencies.json`。
