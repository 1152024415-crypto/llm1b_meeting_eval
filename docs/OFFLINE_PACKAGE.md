# Windows 离线包操作手册

这份文档分为“联网区准备”和“黄区运行”。第一次只读与你所在环境对应的一节。

## A. 联网区：一条命令制作完整包

要求：Windows x64、Python 3.11+、至少约 6 GB 可用磁盘。进入仓库根目录执行：

```bat
python scripts\prepare_offline.py --cache-dir D:\proj\llm1b_meeting_eval-cache --output-dir dist
```

脚本下载并校验固定版本的 Python、llama.cpp CPU 运行时、完整 BF16 `Qwen3.5-0.8B` GGUF 及其官方许可文本。模型文件约 1.45 GiB，不是 Q8/Q4 量化权重。断线后再次执行会从 `.part` 文件续传；校验通过的缓存不会重下。产物是：

```text
dist\llm1b_meeting_eval-offline\
dist\llm1b_meeting_eval-offline-0.2.0.zip
dist\llm1b_meeting_eval-offline-0.2.0.zip.sha256
```

制作完成后先做运行时校验：

```bat
python scripts\verify_bundle.py --bundle-root dist\llm1b_meeting_eval-offline --smoke-test
```

把 ZIP 和 `.sha256` 一起上传到 GitHub Release 或用获准的介质带入黄区。不要把约 1.45 GiB 的模型提交到 Git 历史。

### 缓存与重建

- `--skip-download`：只允许使用现有缓存，任何缺失或哈希不符都失败。
- `--no-archive`：只生成目录，不压缩 ZIP。
- 依赖清单：`scripts/dependencies.json`。升级其中任何依赖时，必须重新核实官方来源、大小、许可证和 SHA-256。

## B. 黄区：不安装任何环境

### 第一次运行

1. 解压 ZIP，路径尽量短，例如 `D:\meeting_eval`。
2. 把真实文件复制到下面四个目录；不要改变原文件内容。

```text
D:\meeting_eval\data\2m\
D:\meeting_eval\data\2madd12db\
D:\meeting_eval\data\5m\
D:\meeting_eval\data\5madd12db\
```

3. 双击根目录的 `run.bat`。
4. 等待窗口显示结果目录。CPU 首次加载约 1.45 GiB BF16 模型需要时间，运行中不要关闭窗口。

`run.bat` 会使用包内 Python，首次自动从 `config.example.json` 复制出 `config.json`，随后启动本地推理服务。整个过程不需要 PowerShell、pip、Conda、CUDA 或互联网；BF16 模型已经在 ZIP 内，黄区不会下载模型。

### 运行前检查

在 CMD 中进入解压目录并执行：

```bat
runtime\python\python.exe scripts\verify_bundle.py --bundle-root . --smoke-test
runtime\python\python.exe -m meeting_eval --config config.json validate
```

如果 `config.json` 尚不存在，先双击一次 `run.bat`，或复制 `config.example.json` 并改名。

### 中断后续跑

假设上次结果是 `results\run-20260721-153000`：

```bat
run.bat --output-dir results\run-20260721-153000 --resume
```

不要对已有目录省略 `--resume`。续跑不会覆盖 JSONL，已完成且输入、模型、提示词哈希一致的记录会被跳过。

### 只重建报告

```bat
runtime\python\python.exe -m meeting_eval --config config.json report --run-dir results\run-20260721-153000
```

## C. 离线完整性校验

在联网区读取 `.sha256` 记录的 64 位摘要；黄区可用 Windows 自带命令对 ZIP 复核：

```bat
certutil -hashfile llm1b_meeting_eval-offline-0.2.0.zip SHA256
```

两者必须完全一致。解压后再执行 `verify_bundle.py`，它会逐个核对模型、Python、llama-server、提示词和核心代码等关键文件。

## D. 常见现象

- 双击后提示缺模型或运行时：离线包不完整，重新校验 ZIP，不要临时从未知来源补 DLL。
- 没有发现 TXT：检查四个条件目录和扩展名；允许子目录。
- 提示缺 WAV：默认只是警告；若 `require_wav` 为 `true`，该 TXT 会被跳过。
- 速度慢：CPU 推理属于预期；一次只运行一个实例，关闭高占用程序。
- 模型服务未启动：查看对应结果目录中的 `llama-server.log`，再读项目 Skill 的 troubleshooting reference。
