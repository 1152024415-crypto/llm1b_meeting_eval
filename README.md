# llm1b_meeting_eval

在 Windows CPU 上离线运行完整 BF16 `Qwen3.5-0.8B` GGUF 模型，只读取 ASR 生成的 TXT，判断每段对话最可能的现实场景、是否正在开会以及模型自报置信度。项目不训练模型，也不读取 WAV 内容；WAV 只用于人工核对和样本配对。

## 最短使用路径

1. 在可联网电脑运行 `python scripts\prepare_offline.py --cache-dir D:\proj\llm1b_meeting_eval-cache --output-dir dist`。
2. 将 `dist\llm1b_meeting_eval-offline-0.2.0.zip` 带入黄区并解压。
3. 把 TXT/WAV 放入 `data\2m`、`data\2madd12db`、`data\5m`、`data\5madd12db`，双击 `run.bat`。

程序会自动启动随包附带的 `llama-server.exe`，逐个推理 TXT，并把结果保存到 `results\run-日期时间`。黄区不需要联网、安装 Python、安装 CUDA 或运行 PowerShell 脚本。

## 先看哪份文档

- 要了解任务边界、提示词和判断规则：[`docs/SPEC.md`](docs/SPEC.md)
- 要制作、校验或搬运离线包：[`docs/OFFLINE_PACKAGE.md`](docs/OFFLINE_PACKAGE.md)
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

## 开发状态

目标平台是 Windows x64 CPU。默认模型文件约 1.45 GiB，保存的是 BF16 权重，不是 Q8/Q4 量化权重。离线包固定了 Python、llama.cpp 和 Qwen3.5-0.8B BF16 的下载地址、提交、字节数与 SHA-256；详见 `scripts/dependencies.json` 和 `third_party/README.md`。

