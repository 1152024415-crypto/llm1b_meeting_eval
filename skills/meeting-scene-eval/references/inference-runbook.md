# 推理运行手册

## 何时读取

制作联网区离线包、在 Windows 黄区首次运行、运行前校验、中断续跑或重建报告时读取。

## 不需要读取的情况

只解释指标或只审核提示词时不需要读取。

## 联网区准备

从仓库根目录运行：

```bat
python scripts\prepare_offline.py --cache-dir D:\proj\llm1b_meeting_eval-cache --output-dir dist
python scripts\verify_bundle.py --bundle-root dist\llm1b_meeting_eval-offline --smoke-test
```

将 ZIP 与 `.sha256` 一起搬运。模型只放 GitHub Release 或离线介质，不提交 Git。

## 黄区运行

解压后把文件放进四个 `data` 子目录，双击 `run.bat`。它调用包内 Python 并启动本机 llama.cpp，不需要安装依赖。

中断续跑示例：

```bat
run.bat --output-dir results\run-20260721-153000 --resume
```

只重建报告：

```bat
runtime\python\python.exe -m meeting_eval --config config.json report --run-dir results\run-20260721-153000
```

完整步骤和校验方式见仓库根目录 `docs/OFFLINE_PACKAGE.md`。

