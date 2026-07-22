# Qwen3.5-2B Q4_K_M Upgrade Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将 Windows CPU 离线包的默认模型升级为从 Qwen 官方 Qwen3.5-2B 固定提交自行转换的 Q4_K_M GGUF，并完成真实推理、干净解压复验和 GitHub 发布。

**Architecture:** 保持 Python 标准库业务编排和 llama.cpp 本地服务不变。新增一个只供联网准备区使用的 Python 模型构建器，固定官方权重提交、llama.cpp 版本、文本主干转换参数和 Q4_K_M 量化参数；离线打包只接受与清单大小和 SHA-256 完全匹配的缓存模型。

**Tech Stack:** Python 3.11 标准库、`unittest`、llama.cpp b9637、Qwen3.5-2B、GGUF Q4_K_M、Git、GitHub Releases

---

### Task 1: 生成并审计候选 GGUF

**Files:**
- Generated outside Git: `D:/proj/llm1b_meeting_eval-cache/Qwen3.5-2B-Q4_K_M.gguf`
- Generated outside Git: `D:/proj/llm1b_meeting_eval-cache/Qwen3.5-2B-build-receipt.json`

- [ ] **Step 1: 固定官方源**

确认 `Qwen/Qwen3.5-2B` 的提交是 `15852e8c16360a2fea060d615a32b45270f8a8fc`，safetensors 的官方 LFS 大小是 `4548221488`，SHA-256 是 `aa33250c4fc64891ddfaba3a314fd9542ea371843c387178b425fbcc5ed680b1`。

- [ ] **Step 2: 校验下载权重**

运行：

```bat
python -c "import hashlib,pathlib; p=pathlib.Path(r'D:\proj\llm1b_meeting_eval-cache\Qwen3.5-2B-official-15852e8\model.safetensors-00001-of-00001.safetensors'); h=hashlib.sha256(); f=p.open('rb'); [h.update(b) for b in iter(lambda:f.read(16777216),b'')]; print(p.stat().st_size,h.hexdigest())"
```

预期：输出大小 `4548221488` 和官方 SHA-256；不匹配时禁止继续。

- [ ] **Step 3: 转换文本主干**

使用 `llama.cpp b9637` 源码提交 `aedb2a5e9ca3d4064148bbb919e0ddc0c1b70ab3` 运行：

```bat
D:\proj\llm1b_meeting_eval-cache\model-builder-venv\Scripts\python.exe convert_hf_to_gguf.py D:\proj\llm1b_meeting_eval-cache\Qwen3.5-2B-official-15852e8 --outfile D:\proj\llm1b_meeting_eval-cache\Qwen3.5-2B-F16.gguf --outtype f16 --no-mtp
```

预期：生成 Qwen3.5 文本 GGUF；没有 mmproj 和独立 MTP 文件。

- [ ] **Step 4: 量化为 Q4_K_M**

从固定 Windows CPU 发布包提取 `llama-quantize.exe` 及 DLL，然后运行：

```bat
llama-quantize.exe D:\proj\llm1b_meeting_eval-cache\Qwen3.5-2B-F16.gguf D:\proj\llm1b_meeting_eval-cache\Qwen3.5-2B-Q4_K_M.gguf Q4_K_M
```

预期：退出码 0；输出显示 `Q4_K_M`。

- [ ] **Step 5: 写构建回执**

计算最终 GGUF 的精确字节数和 SHA-256，写入 JSON 回执，包含官方源提交、llama.cpp 标签与提交、`--no-mtp`、`f16` 和 `Q4_K_M`。后续测试和依赖清单使用这两个实测常量，不使用估算值。

### Task 2: 用失败测试锁定 0.3.0 模型发布契约

**Files:**
- Modify: `tests/test_distribution.py`
- Modify: `tests/test_config.py`
- Modify: `tests/test_docs.py`
- Create: `tests/test_model_builder.py`

- [ ] **Step 1: 写模型清单失败测试**

将依赖测试改为断言：

```python
self.assertEqual(payload["schema_version"], 2)
self.assertEqual(payload["bundle_version"], "0.3.0")
self.assertEqual(model["name"], "Qwen3.5-2B Q4_K_M")
self.assertEqual(model["source_revision"], "15852e8c16360a2fea060d615a32b45270f8a8fc")
self.assertEqual(model["builder_version"], "b9637")
self.assertEqual(model["quantization"], "Q4_K_M")
self.assertEqual(model["kind"], "generated")
self.assertEqual(model["size"], 1_274_396_160)
self.assertEqual(
    model["sha256"],
    "7217a0fc69ea4f201fd9abe05361ccfd4d7537cd5f1c605711cd6a6568902e8d",
)
```

以上字节数和 SHA-256 来自 Task 1 使用官方权重与 llama.cpp b9637 实际生成的文件，不使用估算值。

- [ ] **Step 2: 写生成依赖失败测试**

增加测试：缓存中存在且哈希匹配的 `kind=generated` 文件可以打包；缺失时 `prepare_offline.py` 必须失败并提示运行 `scripts/build_qwen35_2b_model.py`，不能发起模型 URL 下载。

- [ ] **Step 3: 写构建器命令失败测试**

导入构建器纯函数并断言：

```python
self.assertIn("--no-mtp", conversion_command)
self.assertIn("f16", conversion_command)
self.assertEqual(quantize_command[-1], "Q4_K_M")
self.assertNotIn("--mmproj", conversion_command)
self.assertNotIn("--mtp", conversion_command)
```

- [ ] **Step 4: 写配置和文档失败测试**

配置必须使用 `models/Qwen3.5-2B-Q4_K_M.gguf`；README、规格和离线包文档必须包含 `Qwen3.5-2B` 与 `Q4_K_M`，且不能把当前模型描述成 BF16。

- [ ] **Step 5: 运行红灯测试**

运行：

```bat
python -m unittest tests.test_distribution tests.test_config tests.test_docs tests.test_model_builder -v
```

预期：因旧 `0.2.0`、旧模型路径、缺少构建器和生成依赖处理而失败，不得是测试导入语法错误。

- [ ] **Step 6: 提交测试**

检查 `.agent/config.yml`；不存在时按 `auto_commit: true`。运行：

```bat
git add tests
git commit -m "test: specify Qwen3.5 2B Q4 bundle"
```

### Task 3: 实现可复现模型构建和离线打包

**Files:**
- Create: `scripts/build_qwen35_2b_model.py`
- Modify: `scripts/prepare_offline.py`
- Modify: `scripts/dependencies.json`
- Modify: `config.example.json`
- Modify: `pyproject.toml`
- Modify: `src/meeting_eval/__init__.py`

- [ ] **Step 1: 实现纯命令构造函数**

构建器公开以下可测试函数：

```python
def conversion_command(python: Path, converter: Path, source: Path, output: Path) -> list[str]:
    return [str(python), str(converter), str(source), "--outfile", str(output), "--outtype", "f16", "--no-mtp"]

def quantize_command(executable: Path, source: Path, output: Path) -> list[str]:
    return [str(executable), str(source), str(output), "Q4_K_M"]
```

- [ ] **Step 2: 实现联网准备流程**

构建器读取 `dependencies.json`，将官方模型文件下载到固定提交目录，核对官方 safetensors 大小和 SHA-256，获取并核对 llama.cpp b9637，创建缓存构建环境，执行转换和量化。最终 GGUF 只有与清单大小和 SHA-256 一致时才移动到正式缓存文件名。

- [ ] **Step 3: 支持 generated 依赖**

在 `_cached_dependency` 中检测 `kind == "generated"`。哈希匹配时复用缓存；缺失或不匹配时抛出包含以下命令的 `PreparationError`：

```text
python scripts\build_qwen35_2b_model.py --cache-dir <缓存目录>
```

不得调用 `_download_with_resume` 下载生成模型条目的说明 URL。

- [ ] **Step 4: 更新发布清单和版本**

将清单升为 schema 2、bundle `0.3.0`，填入 Task 1 的实测大小和哈希，记录：

```json
{
  "id": "model",
  "name": "Qwen3.5-2B Q4_K_M",
  "version": "15852e8c16360a2fea060d615a32b45270f8a8fc+b9637+Q4_K_M",
  "source_revision": "15852e8c16360a2fea060d615a32b45270f8a8fc",
  "builder_version": "b9637",
  "quantization": "Q4_K_M",
  "file_name": "Qwen3.5-2B-Q4_K_M.gguf",
  "kind": "generated"
}
```

- [ ] **Step 5: 运行绿灯测试**

运行：

```bat
python -m unittest tests.test_distribution tests.test_config tests.test_model_builder -v
```

预期：全部通过。

- [ ] **Step 6: 提交实现**

检查 `.agent/config.yml`；不存在时按 `auto_commit: true`。运行：

```bat
git add scripts config.example.json pyproject.toml src tests
git commit -m "feat: build Qwen3.5 2B Q4 model"
```

### Task 4: 更新渐进式文档

**Files:**
- Modify: `README.md`
- Modify: `docs/SPEC.md`
- Modify: `docs/OFFLINE_PACKAGE.md`
- Modify: `third_party/README.md`
- Modify: `skills/meeting-scene-eval/references/development.md`
- Modify: `CHANGELOG.md`

- [ ] **Step 1: 更新首屏与规格**

README 首屏明确默认模型是 Qwen3.5-2B Q4_K_M、模型约 1.19 GiB、黄区仍只需解压和双击。规格记录官方源、固定转换、量化类型和实验版本隔离。

- [ ] **Step 2: 更新白区准备与黄区运行说明**

`docs/OFFLINE_PACKAGE.md` 先给最短路径：优先从 GitHub Release 下载完整 ZIP；仅重建者才展开执行构建器和 `prepare_offline.py`。不得要求黄区安装 Python、Git、pip 或 llama.cpp。

- [ ] **Step 3: 更新第三方和 Skill 开发参考**

记录 Qwen Apache 2.0、llama.cpp MIT、官方源提交、b9637 和最终 SHA-256；保留 TXT-only、`--reasoning off` 和不可混合旧结果的不变量。

- [ ] **Step 4: 运行文档测试**

运行：

```bat
python -m unittest tests.test_docs -v
```

预期：全部通过，README 不超过 200 行。

- [ ] **Step 5: 提交文档**

检查 `.agent/config.yml`；不存在时按 `auto_commit: true`。运行：

```bat
git add README.md docs third_party skills CHANGELOG.md tests/test_docs.py
git commit -m "docs: explain Qwen3.5 2B Q4 offline use"
```

### Task 5: 构建离线包并做真实 CPU 推理

**Files:**
- Generated outside Git: `dist/llm1b_meeting_eval-offline-0.3.0.zip`
- Generated outside Git: `dist/llm1b_meeting_eval-offline-0.3.0.zip.sha256`

- [ ] **Step 1: 运行完整单元验证**

```bat
python scripts\test.py
python -m compileall -q src scripts tests
git diff --check
```

预期：所有测试通过，编译和 diff 检查退出码均为 0。

- [ ] **Step 2: 重建离线目录和 ZIP**

```bat
python scripts\prepare_offline.py --cache-dir D:\proj\llm1b_meeting_eval-cache --output-dir dist --skip-download
python scripts\verify_bundle.py --bundle-root dist\llm1b_meeting_eval-offline --smoke-test
```

预期：模型、Python、llama-server、提示词和关键文件校验全部 PASS。

- [ ] **Step 3: 运行临时 TXT 数据**

在仓库外临时目录创建四个条件目录，每个只放自造的约 10 句会议对话 TXT。用离线包运行一次，断言 `predictions.jsonl` 中 `status=ok`，三行输出可解析，且 CSV、汇总和运行清单存在。不得复制或使用真实数据。

- [ ] **Step 4: 干净解压复验**

把 ZIP 解压到新的临时目录，运行 `verify_bundle.py --smoke-test`，再用同一自造 TXT 端到端推理。检查 ZIP 不包含 `config.json`、`results/` 内容或测试数据。

### Task 6: 完成分支并发布 GitHub

**Files:**
- Modify only if verification exposes a tested defect

- [ ] **Step 1: 最终新鲜验证**

```bat
python scripts\test.py
python -m compileall -q src scripts tests
git diff --check
git status --short
```

预期：测试全通过、无编译错误、无空白错误；工作树只含预期提交。

- [ ] **Step 2: 合并到 main 并复验**

检查 `.agent/config.yml`；不存在时按 `auto_commit: true`。在主工作树拉取远端、快进或合并 `codex/qwen35-2b-q4`，再运行完整测试。

- [ ] **Step 3: 推送代码**

```bat
git push origin main
```

预期：远端 `main` 指向本地最终提交。

- [ ] **Step 4: 发布离线 ZIP**

使用已有 GitHub 凭据创建 `v0.3.0` Release 并上传 `llm1b_meeting_eval-offline-0.3.0.zip` 及 `.sha256`。若 GitHub 的单资产大小限制或凭据能力拒绝上传，必须保留本地已验证 ZIP并如实报告，不能声称发布成功。

- [ ] **Step 5: 核对远端**

读取 GitHub 提交和 Release 元数据，确认提交 SHA、标签、资产名称和资产字节数与本地一致。
