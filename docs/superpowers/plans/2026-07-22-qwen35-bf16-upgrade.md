# Qwen3.5-0.8B BF16 Upgrade Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将 Windows CPU 离线评测包的默认模型升级为完整 BF16 `Qwen3.5-0.8B`，并通过真实模型推理和干净离线包复验。

**Architecture:** 保留现有 Python 标准库编排、llama.cpp 本地服务、固定三行输出和报告格式，只替换受校验和保护的模型及许可证依赖。先用单元测试锁定版本、文件名、固定提交、字节数、SHA-256 和文档口径，再下载到仓库外缓存、组装便携包并在 Windows CPU 上执行端到端推理。

**Tech Stack:** Python 3.11 标准库、`unittest`、llama.cpp Windows x64 CPU b9637、GGUF BF16、Git/GitHub

---

## 文件职责

- `tests/test_distribution.py`：锁定发布版本、模型来源、完整性元数据和离线包关键文件。
- `tests/test_config.py`：锁定默认配置中的 BF16 模型路径。
- `tests/test_docs.py`：锁定用户入口文档的新模型和精度口径。
- `scripts/dependencies.json`：保存所有离线依赖的固定版本、URL、大小和 SHA-256。
- `scripts/prepare_offline.py`：把已校验的模型和许可证放入便携包固定位置。
- `config.example.json`：给运行入口提供默认模型相对路径。
- `pyproject.toml`、`src/meeting_eval/__init__.py`：保存项目版本 `0.2.0`。
- `README.md`、`docs/SPEC.md`、`docs/OFFLINE_PACKAGE.md`、`third_party/README.md`、`skills/meeting-scene-eval/references/development.md`、`CHANGELOG.md`：按渐进式披露更新模型、体积、构建和验证说明。

### Task 1: 用失败测试锁定 Qwen3.5 BF16 发布契约

**Files:**
- Modify: `tests/test_distribution.py`
- Modify: `tests/test_config.py`
- Modify: `tests/test_docs.py`

- [ ] **Step 1: 添加依赖和关键文件断言**

在 `test_dependency_manifest_is_pinned_to_official_sources` 中增加以下断言，并把缓存夹具的许可证目标改为 `Qwen3.5-LICENSE.txt`：

```python
self.assertEqual(payload["bundle_version"], "0.2.0")
model = next(item for item in dependencies if item["id"] == "model")
self.assertEqual(model["name"], "Qwen3.5-0.8B-GGUF BF16")
self.assertEqual(model["version"], "8fea620810c4afa23dd6443f999a48574c1611a3")
self.assertEqual(model["file_name"], "Qwen3.5-0.8B-BF16.gguf")
self.assertEqual(model["size"], 1557662496)
self.assertEqual(
    model["sha256"],
    "aa54e16309475325f13544ae94ce20d928302f668cff45f720bf8ffb47030c37",
)
self.assertIn(model["version"], model["url"])
self.assertIn("Qwen3.5-0.8B-GGUF", model["url"])
```

- [ ] **Step 2: 添加默认配置和文档断言**

在配置测试中断言 `models/Qwen3.5-0.8B-BF16.gguf`；在文档测试中断言 `README.md`、`docs/SPEC.md` 和 `docs/OFFLINE_PACKAGE.md` 都包含 `Qwen3.5-0.8B` 与 `BF16`，且当前模型说明不把它称为量化权重。

- [ ] **Step 3: 运行测试并确认因旧发布信息失败**

Run: `python scripts/test.py`

Expected: FAIL；失败位置必须指向 `0.1.0`、Qwen2.5 文件名、旧许可证路径或缺少 Qwen3.5/BF16 文档，而不是测试加载异常。

- [ ] **Step 4: 提交失败测试（若允许自动提交）**

检查 `.agent/config.yml`；文件不存在时按 `auto_commit: true` 处理。运行 `git add tests && git commit -m "test: specify Qwen3.5 BF16 bundle"`。若明确配置为 `auto_commit: false`，跳过暂存和提交并记录该设置。

### Task 2: 最小实现模型和版本升级

**Files:**
- Modify: `scripts/dependencies.json`
- Modify: `scripts/prepare_offline.py`
- Modify: `config.example.json`
- Modify: `pyproject.toml`
- Modify: `src/meeting_eval/__init__.py`

- [ ] **Step 1: 更新固定依赖元数据**

把清单版本改为 `0.2.0`，把 `model` 条目改为：

```json
{
  "id": "model",
  "name": "Qwen3.5-0.8B-GGUF BF16",
  "version": "8fea620810c4afa23dd6443f999a48574c1611a3",
  "file_name": "Qwen3.5-0.8B-BF16.gguf",
  "url": "https://huggingface.co/ggml-org/Qwen3.5-0.8B-GGUF/resolve/8fea620810c4afa23dd6443f999a48574c1611a3/Qwen3.5-0.8B-BF16.gguf?download=true",
  "sha256": "aa54e16309475325f13544ae94ce20d928302f668cff45f720bf8ffb47030c37",
  "size": 1557662496,
  "license_url": "https://huggingface.co/Qwen/Qwen3.5-0.8B/blob/main/LICENSE",
  "kind": "file"
}
```

把 `model_license` 固定到 Qwen 官方提交 `2fc06364715b967f1860aea9cf38778875588b17`，文件名 `Qwen3.5-LICENSE.txt`、大小 `11544`、SHA-256 `bbedc3fda3305820b977265f01b8619d87570a6739de3a5582c3464840f1e57a`。

- [ ] **Step 2: 更新离线包安装路径和版本**

在 `scripts/prepare_offline.py` 中把模型许可证目标与关键路径改为 `third_party/licenses/Qwen3.5-LICENSE.txt`；把配置模型路径改为 `models/Qwen3.5-0.8B-BF16.gguf`；把两个项目版本位置改为 `0.2.0`。

- [ ] **Step 3: 运行聚焦测试**

Run: `python -m unittest tests.test_distribution tests.test_config -v`

Expected: 所有聚焦测试 PASS。

- [ ] **Step 4: 运行完整测试**

Run: `python scripts/test.py`

Expected: 除 Task 3 尚未更新的文档断言外无失败；若文档测试也已满足，则全部 PASS。

- [ ] **Step 5: 提交实现（若允许自动提交）**

检查 `.agent/config.yml`；文件不存在时按 `auto_commit: true` 处理。运行 `git add scripts/dependencies.json scripts/prepare_offline.py config.example.json pyproject.toml src/meeting_eval/__init__.py && git commit -m "feat: use Qwen3.5 0.8B BF16"`。若明确配置为 `auto_commit: false`，跳过暂存和提交并记录该设置。

### Task 3: 更新渐进式文档和黄区操作说明

**Files:**
- Modify: `README.md`
- Modify: `docs/SPEC.md`
- Modify: `docs/OFFLINE_PACKAGE.md`
- Modify: `third_party/README.md`
- Modify: `skills/meeting-scene-eval/references/development.md`
- Modify: `CHANGELOG.md`

- [ ] **Step 1: 更新短入口说明**

在 `README.md` 首屏明确默认模型是完整 BF16 `Qwen3.5-0.8B`、GGUF 约 1.45 GiB、黄区仍只需双击 `run.bat`；保持 README 不超过 200 行并继续链接三份详细文档。

- [ ] **Step 2: 更新详细规格和离线手册**

在 `docs/SPEC.md` 写明模型实验条件和非量化精度；在 `docs/OFFLINE_PACKAGE.md` 把 ZIP 名称改为 `llm1b_meeting_eval-offline-0.2.0.zip`，说明 BF16 模型已经装入包中且黄区不下载模型。

- [ ] **Step 3: 更新维护说明、许可证说明和日志**

将当前第三方模型及许可证名称改为 Qwen3.5；在开发参考中写明固定文件名、提交和重新构建命令；在 `CHANGELOG.md` 顶部增加 `0.2.0`，保留 `0.1.0` 历史记录。

- [ ] **Step 4: 运行文档测试和文本扫描**

Run: `python -m unittest tests.test_docs -v`

Expected: PASS。

Run: `rg -n "Qwen2\.5|1\.5B|Q4_K_M|0\.1\.0" README.md docs/SPEC.md docs/OFFLINE_PACKAGE.md third_party/README.md skills/meeting-scene-eval/references CHANGELOG.md`

Expected: 只允许 `CHANGELOG.md` 的历史 `0.1.0`/Qwen2.5 记录，当前操作文档不出现旧默认模型。

- [ ] **Step 5: 提交文档（若允许自动提交）**

检查 `.agent/config.yml`；文件不存在时按 `auto_commit: true` 处理。运行 `git add README.md docs/SPEC.md docs/OFFLINE_PACKAGE.md third_party/README.md skills/meeting-scene-eval/references/development.md CHANGELOG.md tests/test_docs.py && git commit -m "docs: explain Qwen3.5 BF16 offline use"`。若明确配置为 `auto_commit: false`，跳过暂存和提交并记录该设置。

### Task 4: 下载并验证完整 BF16 依赖

**Files:**
- Read: `scripts/dependencies.json`
- Generated outside Git: `D:/proj/llm1b_meeting_eval-cache/Qwen3.5-0.8B-BF16.gguf`
- Generated and ignored: `dist/llm1b_meeting_eval-offline/`

- [ ] **Step 1: 运行完整离线包构建**

Run: `python scripts/prepare_offline.py --cache-dir D:\proj\llm1b_meeting_eval-cache --output-dir dist`

Expected: 下载 1,557,662,496 字节模型，实际 SHA-256 为 `aa54e16309475325f13544ae94ce20d928302f668cff45f720bf8ffb47030c37`，并生成版本 `0.2.0` 目录和 ZIP。

- [ ] **Step 2: 运行便携包自检**

Run: `python scripts/verify_bundle.py --bundle-root dist\llm1b_meeting_eval-offline --smoke-test`

Expected: 清单文件、Python、llama.cpp 和模型校验全部 PASS。

- [ ] **Step 3: 检查模型架构和精度元数据**

用包内 `llama-server.exe` 启动一次模型并检查日志。

Expected: 日志显示 Qwen3.5/Qwen35 架构，主要权重类型为 BF16；不能加载时先保留完整错误日志，再只升级固定的官方 llama.cpp Windows CPU 发布包。

- [ ] **Step 4: 提交兼容性修正（仅实际需要且允许自动提交）**

若无需修正则此步无文件变化。若实际兼容性要求升级 llama.cpp，先用失败复现测试锁定新版本元数据，再更新 `scripts/dependencies.json` 和相关文档。检查 `.agent/config.yml`；文件不存在时按 `auto_commit: true` 处理，并提交为 `fix: support Qwen3.5 GGUF runtime`。若明确配置为 `auto_commit: false`，跳过暂存和提交并记录该设置。

### Task 5: 执行真实会议推理并重建干净 ZIP

**Files:**
- Temporary and ignored: `dist/llm1b_meeting_eval-offline/data/2m/e2e-smoke.txt`
- Temporary and ignored: `dist/llm1b_meeting_eval-offline/results/e2e-smoke/`
- Generated and ignored: `dist/llm1b_meeting_eval-offline-0.2.0.zip`

- [ ] **Step 1: 写入十句会议样本**

使用设计文档指定的接口改造、测试问题、负责人、截止时间、发布节点和会议纪要十句对话，放入 `data/2m/e2e-smoke.txt`。

- [ ] **Step 2: 运行真实 CPU 推理**

Run: `cmd.exe /d /c run.bat --output-dir results\e2e-smoke`

Expected: 进程返回 0；单个样本一次生成三行可解析结果，`status=ok`、`开会？=是`，置信度为 0 到 100 的整数，并生成 JSONL、CSV、汇总和输入清单。

- [ ] **Step 3: 检查结果与日志**

用包内 Python 读取 JSONL，断言 `attempts == 1`、`decision == "yes"`、`status == "ok"`；记录模型原始三行输出、耗时、服务器日志中的架构和精度。

- [ ] **Step 4: 重新构建并确认发布包干净**

Run: `python scripts/prepare_offline.py --cache-dir D:\proj\llm1b_meeting_eval-cache --output-dir dist`

Expected: 新包内 `data` 没有 TXT/WAV，且不存在 `config.json` 和 `results`；再次运行 `verify_bundle.py --smoke-test` 通过并记录 ZIP SHA-256。

- [ ] **Step 5: 提交测试后修正（仅实际需要且允许自动提交）**

若真实推理无需修正则此步无文件变化。若出现可复现的格式问题，先添加失败回归测试，再最小修改提示词或配置。检查 `.agent/config.yml`；文件不存在时按 `auto_commit: true` 处理，并提交为 `fix: stabilize Qwen3.5 meeting output`。若明确配置为 `auto_commit: false`，跳过暂存和提交并记录该设置。

### Task 6: 最终复验、合并并发布 GitHub

**Files:**
- Verify: entire repository
- Publish: branch `main`

- [ ] **Step 1: 运行最终测试矩阵**

Run: `python scripts/test.py`

Expected: 全部测试 PASS。

Run: `python -m compileall -q src scripts tests`

Expected: 返回码 0。

Run: `python scripts/verify_bundle.py --bundle-root dist\llm1b_meeting_eval-offline --smoke-test`

Expected: PASS。

- [ ] **Step 2: 检查差异和工作树**

Run: `git diff --check main...HEAD && git status --short`

Expected: 无空白错误，只有计划内文件；所有代码和文档变更已经提交。

- [ ] **Step 3: 合并到 main 并复验**

在主工作树运行 `git merge --ff-only codex/qwen35-bf16`，再运行 `python scripts/test.py` 和离线包自检。

Expected: 快进合并成功，合并后的测试及自检全部 PASS。

- [ ] **Step 4: 推送 GitHub**

Run: `git push origin main`

Expected: `origin/main` 指向本地 `main` 最新提交；若发布通道允许大文件资产，则把干净 ZIP 作为 `v0.2.0` Release 资产上传，并在发布说明中记录 ZIP SHA-256 和真实推理结果。

- [ ] **Step 5: 记录最终证据**

记录提交 SHA、GitHub 地址、模型实际字节数/SHA-256、ZIP 文件名/SHA-256、测试数量和真实三行输出，作为交付摘要。
