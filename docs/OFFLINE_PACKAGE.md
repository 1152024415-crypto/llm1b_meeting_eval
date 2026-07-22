# Windows 离线包操作手册

按所在环境阅读：黄区只看 A；只有需要重新制作发布包时才看 B 和 C。

## A. 黄区：下载完成后只需解压和双击

### 第一次运行

1. 从 [GitHub v0.3.0 Release](https://github.com/1152024415-crypto/llm1b_meeting_eval/releases/tag/v0.3.0) 取得下面两个文件：

```text
llm1b_meeting_eval-offline-0.3.0.zip
llm1b_meeting_eval-offline-0.3.0.zip.sha256
```

2. 用获准介质带入黄区。在 CMD 中运行并将结果与 `.sha256` 的 64 位摘要比较：

```bat
certutil -hashfile llm1b_meeting_eval-offline-0.3.0.zip SHA256
```

3. 解压到短路径，例如 `D:\meeting_eval`，把真实文件复制到：

```text
D:\meeting_eval\data\2m\
D:\meeting_eval\data\2madd12db\
D:\meeting_eval\data\5m\
D:\meeting_eval\data\5madd12db\
```

4. 双击根目录的 `run.bat`，等待窗口显示结果目录。

包内已经包含便携 Python、llama.cpp 和 `Qwen3.5-2B Q4_K_M` 模型。黄区不需要联网、安装 Python、Git、pip、Conda、CUDA 或 PowerShell；首次加载约 1.19 GiB 模型需要一点时间。

### 运行前检查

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

不要对已有目录省略 `--resume`。输入、模型或提示词哈希变化的样本不会被错误跳过。

### 只重建报告

```bat
runtime\python\python.exe -m meeting_eval --config config.json report --run-dir results\run-20260721-153000
```

## B. 联网区：重新制作完整包

以下步骤只供发布者使用。要求 Windows x64、Python 3.11+、Git、互联网和至少 15 GB 可用磁盘；模型构建依赖由 Python 脚本自动创建在专用缓存目录。

进入仓库根目录，先从固定的 Qwen 官方提交转换并量化模型：

```bat
python scripts\build_qwen35_2b_model.py --cache-dir D:\proj\llm1b_meeting_eval-cache
```

脚本依次校验九个官方源文件、固定 llama.cpp b9637 提交、执行 `--outtype f16 --no-mtp`、量化为 Q4_K_M，并核对最终 GGUF 的精确大小和 SHA-256。断线后可重跑；已校验缓存不会重下。成功回执保存在缓存目录的 `Qwen3.5-2B-build-receipt.json`。

再组装便携 Python、llama.cpp、模型、许可证和项目代码：

```bat
python scripts\prepare_offline.py --cache-dir D:\proj\llm1b_meeting_eval-cache --output-dir dist
python scripts\verify_bundle.py --bundle-root dist\llm1b_meeting_eval-offline --smoke-test
```

产物是：

```text
dist\llm1b_meeting_eval-offline\
dist\llm1b_meeting_eval-offline-0.3.0.zip
dist\llm1b_meeting_eval-offline-0.3.0.zip.sha256
```

不要把 GGUF 或 ZIP 提交到 Git 历史；把 ZIP 和 `.sha256` 作为 GitHub Release 资产发布。

## C. 发布者选项和审计信息

- 模型 GGUF：1,274,396,160 字节；SHA-256 `7217a0fc69ea4f201fd9abe05361ccfd4d7537cd5f1c605711cd6a6568902e8d`。
- `build_qwen35_2b_model.py --skip-download`：只检查现有构建缓存，不联网。
- `build_qwen35_2b_model.py --force`：即使最终模型已校验，也重新转换和量化。
- `prepare_offline.py --skip-download`：所有运行依赖都必须已在缓存中且校验通过。
- `prepare_offline.py --no-archive`：只生成目录，不压缩 ZIP。
- 权威依赖清单：`scripts/dependencies.json`。任何版本、参数、字节数或哈希变化都必须作为新的模型实验版本。

## D. 常见现象

- 双击后提示缺模型或运行时：离线包不完整，重新校验 ZIP，不要从未知来源补 DLL。
- 没有发现 TXT：检查四个条件目录和扩展名；允许子目录。
- 提示缺 WAV：默认只是警告；若 `require_wav` 为 `true`，该 TXT 会被跳过。
- 速度慢：CPU 推理属于预期；一次只运行一个实例，关闭高占用程序。
- 模型服务未启动：查看结果目录中的 `llama-server.log`，再读项目 Skill 的 troubleshooting reference。
