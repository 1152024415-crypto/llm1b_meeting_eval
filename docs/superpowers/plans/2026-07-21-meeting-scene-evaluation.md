# 会议场景小模型推理评测实施计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 构建一个可在 Windows CPU 上离线批量读取四组 ASR TXT、调用约 1.5B Qwen 模型并保存“总结/开会？/置信度”及分组汇总的 GitHub 项目和便携 ZIP。

**Architecture:** Python 标准库代码负责配置、数据发现、提示词、HTTP 调用、解析、断点续跑和报告；一次性启动只监听 `127.0.0.1` 的便携 `llama-server.exe` 加载 GGUF。联网准备脚本下载并校验固定版本的 llama.cpp、Qwen GGUF 和 Python embeddable runtime，黄区用户只运行 `run.bat`。

**Tech Stack:** Python 3 标准库、`unittest`、PowerShell 5.1+、Windows batch、llama.cpp、Qwen2.5-1.5B-Instruct-GGUF Q4_K_M、JSON/JSONL/CSV/Markdown。

---

## 文件职责图

- `src/meeting_eval/domain.py`：跨模块不可变数据类型。
- `src/meeting_eval/config.py`：JSON 配置加载、相对路径解析和启动前校验。
- `src/meeting_eval/discovery.py`：四组 TXT 扫描、编码读取和 WAV 配对。
- `src/meeting_eval/prompting.py`：版本化提示词加载、渲染及格式修复提示。
- `src/meeting_eval/response_parser.py`：三字段容错解析和归一化。
- `src/meeting_eval/llama_client.py`：本机 OpenAI 兼容 HTTP 客户端。
- `src/meeting_eval/server.py`：llama-server 子进程生命周期与健康检查。
- `src/meeting_eval/store.py`：逐行持久化、哈希完成键和续跑索引。
- `src/meeting_eval/report.py`：CSV、Markdown 和错误日志生成。
- `src/meeting_eval/pipeline.py`：单文件及批处理编排。
- `src/meeting_eval/cli.py`：`validate`、`run`、`report` 命令入口。
- `scripts/prepare_offline.ps1`：联网准备机下载、校验、组装和压缩离线包。
- `scripts/verify_bundle.ps1`：不依赖网络的离线包结构与哈希校验。
- `run.bat`：黄区唯一必需入口。
- `skills/meeting-scene-eval/`：供黄区纯 LLM AI 渐进读取的操作技能。

### Task 1: 建立可测试包、领域类型和配置

**Files:**
- Create: `.gitignore`
- Create: `pyproject.toml`
- Create: `config.example.json`
- Create: `src/meeting_eval/__init__.py`
- Create: `src/meeting_eval/domain.py`
- Create: `src/meeting_eval/config.py`
- Create: `tests/__init__.py`
- Create: `tests/test_config.py`

- [ ] **Step 1: 写配置失败测试**

测试必须创建临时项目根目录，断言相对路径以配置文件所在目录解析、默认四组顺序固定、缺少 `data_root` 或 schema 版本错误时抛出 `ConfigError`：

```python
class ConfigTests(unittest.TestCase):
    def test_load_resolves_paths_and_conditions(self):
        cfg = load_config(self.write_config(valid_payload()))
        self.assertEqual(cfg.conditions, ("2m", "2madd12db", "5m", "5madd12db"))
        self.assertEqual(cfg.data_root, self.root / "data")

    def test_rejects_unsupported_schema(self):
        payload = valid_payload()
        payload["schema_version"] = 2
        with self.assertRaisesRegex(ConfigError, "schema_version"):
            load_config(self.write_config(payload))
```

- [ ] **Step 2: 运行测试并确认因包不存在而失败**

Run: `python -m unittest tests.test_config -v`  
Expected: `ModuleNotFoundError: No module named 'meeting_eval'`。

- [ ] **Step 3: 实现最小领域类型和配置加载**

`domain.py` 定义 `MeetingDecision(StrEnum)`、`Sample`、`ParsedResponse`、`PredictionRecord`；`config.py` 定义：

```python
@dataclass(frozen=True)
class AppConfig:
    project_root: Path
    data_root: Path
    results_root: Path
    conditions: tuple[str, ...]
    model_path: Path
    server_path: Path
    prompt_path: Path
    context_size: int
    max_tokens: int
    temperature: float
    seed: int
    request_timeout_seconds: float
    request_retries: int
    format_repair_attempts: int
    server_start_timeout_seconds: float
    server_port: int
    require_wav: bool

def load_config(path: Path) -> AppConfig: ...
def validate_runtime_config(config: AppConfig, require_data: bool = True) -> list[str]: ...
```

配置只接受 schema 1；数值范围在加载时检查；相对路径统一相对 `config.json` 所在目录。`config.example.json` 包含设计规格中的四组和便携目录默认值。

- [ ] **Step 4: 运行配置测试**

Run: `$env:PYTHONPATH='src'; python -m unittest tests.test_config -v`  
Expected: 所有配置测试 `OK`。

- [ ] **Step 5: 提交**

先检查 `.agent/config.yml`；文件不存在，按默认 `auto_commit: true` 执行：

```powershell
git add .gitignore pyproject.toml config.example.json src/meeting_eval tests/test_config.py tests/__init__.py
git commit -m "feat: add configuration foundation"
```

### Task 2: 数据发现、配对与文本解码

**Files:**
- Create: `src/meeting_eval/discovery.py`
- Create: `tests/test_discovery.py`

- [ ] **Step 1: 写失败测试**

覆盖递归稳定排序、大小写扩展名、同名 WAV、缺 WAV 警告、UTF-8 BOM、UTF-8、GB18030、空文件和无法解码：

```python
def test_discover_pairs_and_sorts(self):
    write(self.root / "2m" / "b.txt", "第二条")
    write(self.root / "2m" / "a.TXT", "第一条")
    (self.root / "2m" / "a.wav").write_bytes(b"RIFF")
    samples, issues = discover_samples(self.root, ("2m",), require_wav=False)
    self.assertEqual([s.relative_txt.as_posix() for s in samples], ["2m/a.TXT", "2m/b.txt"])
    self.assertEqual(samples[0].relative_wav.as_posix(), "2m/a.wav")
    self.assertTrue(any(i.code == "missing_wav" for i in issues))

def test_read_gb18030(self):
    path = self.root / "x.txt"
    path.write_bytes("项目进度讨论".encode("gb18030"))
    self.assertEqual(read_asr_text(path).text, "项目进度讨论")
```

- [ ] **Step 2: 运行并确认失败**

Run: `$env:PYTHONPATH='src'; python -m unittest tests.test_discovery -v`  
Expected: 导入 `meeting_eval.discovery` 失败。

- [ ] **Step 3: 实现发现与读取接口**

```python
@dataclass(frozen=True)
class DiscoveryIssue:
    code: str
    condition: str
    relative_path: str
    message: str

@dataclass(frozen=True)
class DecodedText:
    text: str
    encoding: str
    sha256: str

def discover_samples(data_root: Path, conditions: tuple[str, ...], require_wav: bool) -> tuple[list[Sample], list[DiscoveryIssue]]: ...
def read_asr_text(path: Path) -> DecodedText: ...
```

扩展名匹配不区分大小写，输出按条件配置顺序和 POSIX 风格相对路径排序。严格 UTF-8 失败后才尝试 GB18030；去除开头 BOM，不静默替换坏字节。

- [ ] **Step 4: 运行发现测试和全套测试**

Run: `$env:PYTHONPATH='src'; python -m unittest tests.test_discovery -v`  
Expected: `OK`。  
Run: `$env:PYTHONPATH='src'; python -m unittest discover -s tests -v`  
Expected: `OK`。

- [ ] **Step 5: 提交**

检查 `.agent/config.yml` 后执行：

```powershell
git add src/meeting_eval/discovery.py tests/test_discovery.py
git commit -m "feat: discover and decode ASR text files"
```

### Task 3: 中性提示词与三字段解析

**Files:**
- Create: `prompts/meeting_scene_v1.txt`
- Create: `src/meeting_eval/prompting.py`
- Create: `src/meeting_eval/response_parser.py`
- Create: `tests/test_prompting.py`
- Create: `tests/test_response_parser.py`

- [ ] **Step 1: 写提示词与解析失败测试**

```python
def test_prompt_has_only_text_not_path_or_prior(self):
    rendered = render_prompt(self.template, "项目讨论正文")
    self.assertIn("项目讨论正文", rendered)
    self.assertNotIn("2madd12db", rendered)
    self.assertNotIn("全部", rendered)
    self.assertLess(rendered.index("独立总结"), rendered.index("是否正在开会"))

def test_parse_required_shape(self):
    parsed = parse_response("总结：正在讨论进度。\n开会？：是\n置信度：87%")
    self.assertEqual(parsed.decision, MeetingDecision.YES)
    self.assertEqual(parsed.confidence, 87.0)
    self.assertFalse(parsed.format_error)

def test_parse_unknown_and_fractional_confidence(self):
    parsed = parse_response("总结: 线索不足\n开会?: 无法判断\n置信度: 0.42")
    self.assertEqual(parsed.decision, MeetingDecision.UNKNOWN)
    self.assertEqual(parsed.confidence, 42.0)
```

- [ ] **Step 2: 运行并确认失败**

Run: `$env:PYTHONPATH='src'; python -m unittest tests.test_prompting tests.test_response_parser -v`  
Expected: 两个模块导入失败。

- [ ] **Step 3: 实现提示词和解析器**

`meeting_scene_v1.txt` 明确 ASR 噪声、中性开放判断、先总结后会议判断、允许无法判断、禁止外部先验，并以 `{{ASR_TEXT}}` 为唯一变量。实现：

```python
def load_prompt_template(path: Path) -> str: ...
def render_prompt(template: str, asr_text: str) -> str: ...
def render_format_repair(raw_response: str) -> str: ...
def parse_response(raw: str) -> ParsedResponse: ...
```

解析字段标签时容忍 `:`/`：`、`?`/`？` 和空白；会议判断只接受明确同义词；置信度接受 `87%`、`87` 和 `0.87`，越界或缺失均标记格式错误。

- [ ] **Step 4: 运行相关及全套测试**

Run: `$env:PYTHONPATH='src'; python -m unittest tests.test_prompting tests.test_response_parser -v`  
Expected: `OK`。  
Run: `$env:PYTHONPATH='src'; python -m unittest discover -s tests -v`  
Expected: `OK`。

- [ ] **Step 5: 提交**

检查 `.agent/config.yml` 后执行：

```powershell
git add prompts src/meeting_eval/prompting.py src/meeting_eval/response_parser.py tests/test_prompting.py tests/test_response_parser.py
git commit -m "feat: add unbiased prompt and response parser"
```

### Task 4: 本地模型客户端与服务器生命周期

**Files:**
- Create: `src/meeting_eval/llama_client.py`
- Create: `src/meeting_eval/server.py`
- Create: `tests/test_llama_client.py`
- Create: `tests/test_server.py`

- [ ] **Step 1: 写假 HTTP 服务测试**

测试用 `http.server.ThreadingHTTPServer` 返回 OpenAI 兼容 JSON，断言请求只发往回环地址、消息和采样参数正确、503 后重试、超时抛出 `LlamaClientError`：

```python
result = client.chat("分析这段文本")
self.assertEqual(result, "总结：讨论进度\n开会？：是\n置信度：88%")
self.assertEqual(received["messages"][0]["role"], "user")
self.assertEqual(received["temperature"], 0.1)
```

服务器测试使用临时 Python 子进程模拟健康端点，断言上下文管理器退出后进程终止，并拒绝非回环 host。

- [ ] **Step 2: 运行并确认失败**

Run: `$env:PYTHONPATH='src'; python -m unittest tests.test_llama_client tests.test_server -v`  
Expected: 客户端和服务器模块导入失败。

- [ ] **Step 3: 实现客户端与服务器**

```python
class LlamaClient:
    def __init__(self, base_url: str, timeout: float, retries: int, generation: GenerationConfig): ...
    def chat(self, prompt: str) -> str: ...

class LlamaServer:
    def __init__(self, executable: Path, model: Path, port: int, context_size: int, start_timeout: float, log_path: Path): ...
    def __enter__(self) -> "LlamaServer": ...
    def __exit__(self, exc_type, exc, tb) -> None: ...
```

HTTP 使用 `urllib.request`，JSON 请求显式 UTF-8；仅重试连接错误、429 和 5xx；服务器命令固定 `--host 127.0.0.1 --port ... --model ... --ctx-size ...`，日志重定向到结果目录。

- [ ] **Step 4: 运行测试**

Run: `$env:PYTHONPATH='src'; python -m unittest tests.test_llama_client tests.test_server -v`  
Expected: `OK`。  
Run: `$env:PYTHONPATH='src'; python -m unittest discover -s tests -v`  
Expected: `OK`。

- [ ] **Step 5: 提交**

检查 `.agent/config.yml` 后执行：

```powershell
git add src/meeting_eval/llama_client.py src/meeting_eval/server.py tests/test_llama_client.py tests/test_server.py
git commit -m "feat: manage local llama inference runtime"
```

### Task 5: 增量存储、断点续跑和报告

**Files:**
- Create: `src/meeting_eval/store.py`
- Create: `src/meeting_eval/report.py`
- Create: `tests/test_store.py`
- Create: `tests/test_report.py`

- [ ] **Step 1: 写失败测试**

```python
def test_append_is_immediately_visible_and_resume_key_loads(self):
    store = PredictionStore(self.path)
    store.append(record("2m/a.txt", "input-hash"))
    self.assertIn(("2m", "2m/a.txt", "input-hash", "model-hash", "prompt-hash"), store.completed_keys())

def test_summary_uses_recognition_rate_not_accuracy(self):
    report = build_summary([yes_record("2m"), unknown_record("2m"), no_record("5m")])
    self.assertIn("会议识别率", report)
    self.assertNotIn("准确率", report)
    self.assertIn("2m | 2 | 1 | 0 | 1 | 50.00%", report)
```

- [ ] **Step 2: 运行并确认失败**

Run: `$env:PYTHONPATH='src'; python -m unittest tests.test_store tests.test_report -v`  
Expected: 两个模块导入失败。

- [ ] **Step 3: 实现增量存储与报告**

```python
class PredictionStore:
    def append(self, record: PredictionRecord) -> None: ...
    def records(self) -> list[PredictionRecord]: ...
    def completed_keys(self) -> set[tuple[str, str, str, str, str]]: ...

def write_predictions_csv(records: Iterable[PredictionRecord], path: Path) -> None: ...
def write_summary(records: Iterable[PredictionRecord], issues: Iterable[DiscoveryIssue], path: Path) -> None: ...
def write_errors(records: Iterable[PredictionRecord], issues: Iterable[DiscoveryIssue], path: Path) -> None: ...
```

追加每行后 `flush` 和 `os.fsync`；读取时忽略并报告末尾不完整行；CSV 使用 `utf-8-sig`；Markdown 固定声明全正样本、无负样本和未校准置信度限制。

- [ ] **Step 4: 运行测试**

Run: `$env:PYTHONPATH='src'; python -m unittest tests.test_store tests.test_report -v`  
Expected: `OK`。  
Run: `$env:PYTHONPATH='src'; python -m unittest discover -s tests -v`  
Expected: `OK`。

- [ ] **Step 5: 提交**

检查 `.agent/config.yml` 后执行：

```powershell
git add src/meeting_eval/store.py src/meeting_eval/report.py tests/test_store.py tests/test_report.py
git commit -m "feat: persist and summarize evaluation results"
```

### Task 6: 批处理管线和 CLI

**Files:**
- Create: `src/meeting_eval/pipeline.py`
- Create: `src/meeting_eval/cli.py`
- Create: `src/meeting_eval/__main__.py`
- Create: `tests/test_pipeline.py`
- Create: `tests/test_cli.py`

- [ ] **Step 1: 写端到端假模型失败测试**

创建四条件临时数据和返回固定三字段结果的 fake client，断言每条立即写入、坏文件不阻断、格式错误触发一次纯格式修复、相同完成键续跑时不重复请求，并生成四个结果文件：

```python
result = run_pipeline(config, client=fake_client, output_dir=output_dir)
self.assertEqual(result.processed, 4)
self.assertEqual(result.skipped, 0)
self.assertTrue((output_dir / "predictions.jsonl").exists())
self.assertTrue((output_dir / "predictions.csv").exists())
self.assertTrue((output_dir / "summary.md").exists())
self.assertTrue((output_dir / "run_manifest.json").exists())
```

CLI 测试断言 `validate` 不启动模型，`report --run-dir` 可重建报告，`run --resume` 使用指定目录。

- [ ] **Step 2: 运行并确认失败**

Run: `$env:PYTHONPATH='src'; python -m unittest tests.test_pipeline tests.test_cli -v`  
Expected: 管线和 CLI 模块导入失败。

- [ ] **Step 3: 实现管线和 CLI**

```python
def run_pipeline(config: AppConfig, client: ChatClient, output_dir: Path, resume: bool = False) -> RunResult: ...
def build_manifest(config: AppConfig, prompt_hash: str, model_hash: str) -> dict[str, object]: ...
def main(argv: Sequence[str] | None = None) -> int: ...
```

`run` 默认创建 `results/run-YYYYMMDD-HHMMSS`；若不注入 client，则在 `LlamaServer` 上下文中创建 `LlamaClient`。捕获 Ctrl+C 后仍生成部分报告并返回 130；单样本失败记录为 error 后继续。

- [ ] **Step 4: 运行 CLI 和全套测试**

Run: `$env:PYTHONPATH='src'; python -m unittest tests.test_pipeline tests.test_cli -v`  
Expected: `OK`。  
Run: `$env:PYTHONPATH='src'; python -m unittest discover -s tests -v`  
Expected: `OK`。

- [ ] **Step 5: 提交**

检查 `.agent/config.yml` 后执行：

```powershell
git add src/meeting_eval/pipeline.py src/meeting_eval/cli.py src/meeting_eval/__main__.py tests/test_pipeline.py tests/test_cli.py
git commit -m "feat: run resumable meeting evaluation pipeline"
```

### Task 7: Windows 一键运行与可复现离线包

**Files:**
- Create: `run.bat`
- Create: `scripts/run.ps1`
- Create: `scripts/dependencies.json`
- Create: `scripts/prepare_offline.ps1`
- Create: `scripts/verify_bundle.ps1`
- Create: `tests/test_distribution.py`
- Create: `third_party/README.md`

- [ ] **Step 1: 写发行结构失败测试**

`tests/test_distribution.py` 读取 `dependencies.json`，验证每项包含 `name/version/url/sha256/license_url`，URL 只允许官方 GitHub、Hugging Face Qwen 和 python.org 域；验证 `run.bat` 只委托给 PowerShell，且 `.gitignore` 排除模型、运行时、数据、结果和 dist。

- [ ] **Step 2: 运行并确认失败**

Run: `$env:PYTHONPATH='src'; python -m unittest tests.test_distribution -v`  
Expected: 缺少发行文件导致失败。

- [ ] **Step 3: 实现运行入口和依赖清单**

`run.bat` 使用 `%~dp0` 定位项目并执行：

```bat
@echo off
setlocal
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\run.ps1" %*
exit /b %ERRORLEVEL%
```

`run.ps1` 优先使用 `runtime\python\python.exe`，开发环境可显式传 `-PythonExe`；不存在 `config.json` 时从模板复制；设置嵌入式 Python 的源代码路径并执行 `-m meeting_eval run`。

`dependencies.json` 固定官方 Qwen2.5-1.5B-Instruct Q4_K_M、Windows CPU llama.cpp 和 Python embeddable x64 的版本、直接 URL 与实测 SHA-256。

- [ ] **Step 4: 实现并验证打包脚本**

`prepare_offline.ps1` 使用 `Invoke-WebRequest` 的可恢复缓存，逐项 `Get-FileHash -Algorithm SHA256`，解压至 staging，写入 Python `._pth` 使其能导入 `src`，复制必要项目文件，调用 `verify_bundle.ps1` 后使用 `Compress-Archive` 生成 ZIP 和 `.sha256`。

`verify_bundle.ps1` 检查 `run.bat`、配置、提示词、Python、llama-server、模型及每个哈希；`-SmokeTest` 时运行 `python -m meeting_eval validate`。

Run: `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/prepare_offline.ps1 -SkipDownload -FixtureRoot tests/fixtures/distribution`  
Expected: 在小型假依赖夹具上生成并验证 ZIP。

- [ ] **Step 5: 运行测试**

Run: `$env:PYTHONPATH='src'; python -m unittest tests.test_distribution -v`  
Expected: `OK`。  
Run: `$env:PYTHONPATH='src'; python -m unittest discover -s tests -v`  
Expected: `OK`。

- [ ] **Step 6: 提交**

检查 `.agent/config.yml` 后执行：

```powershell
git add run.bat scripts tests/test_distribution.py third_party .gitignore
git commit -m "feat: add portable Windows offline bundle"
```

### Task 8: 渐进式人类文档、规格与黄区 AI Skill

**Files:**
- Create: `README.md`
- Create: `AGENTS.md`
- Create: `docs/SPEC.md`
- Create: `docs/OFFLINE_PACKAGE.md`
- Create: `docs/RESULT_GUIDE.md`
- Create: `skills/meeting-scene-eval/SKILL.md`
- Create: `skills/meeting-scene-eval/references/data-layout.md`
- Create: `skills/meeting-scene-eval/references/prompt-contract.md`
- Create: `skills/meeting-scene-eval/references/inference-runbook.md`
- Create: `skills/meeting-scene-eval/references/output-format.md`
- Create: `skills/meeting-scene-eval/references/troubleshooting.md`
- Create: `skills/meeting-scene-eval/references/development.md`
- Create: `tests/test_docs.py`

- [ ] **Step 1: 写文档路由失败测试**

测试 README 不超过约 200 行并链接三个深层文档；AGENTS 链接 SKILL；SKILL frontmatter 有 name/description，包含六个 reference 路由，且所有相对链接存在；README、SPEC、RESULT_GUIDE 都明确“无负样本、不是准确率、置信度未校准”。

- [ ] **Step 2: 运行并确认失败**

Run: `$env:PYTHONPATH='src'; python -m unittest tests.test_docs -v`  
Expected: 文档文件不存在导致失败。

- [ ] **Step 3: 写人类渐进式文档**

README 只提供目的、隐私限制、三步运行、结果位置和按任务链接。`docs/SPEC.md` 是面向使用者的权威运行契约；`OFFLINE_PACKAGE.md` 给出联网准备、缓存续传、ZIP 校验、黄区解压和 GitHub Release 操作；`RESULT_GUIDE.md` 逐列解释 JSONL/CSV/汇总及正确统计口径。

- [ ] **Step 4: 写黄区 AI Skill**

`SKILL.md` 保持简短，声明核心不变量和任务路由。每个 reference 第一屏包含：

```markdown
## 何时读取
...

## 不需要读取的情况
...
```

运行、改提示词、理解输出、排错和开发分别只路由到相关 reference。开发文档列出测试命令和禁止修改原始数据、禁止将会议先验写入提示词、禁止把会议识别率称作准确率。

- [ ] **Step 5: 运行文档和全套测试**

Run: `$env:PYTHONPATH='src'; python -m unittest tests.test_docs -v`  
Expected: `OK`。  
Run: `$env:PYTHONPATH='src'; python -m unittest discover -s tests -v`  
Expected: `OK`。

- [ ] **Step 6: 提交**

检查 `.agent/config.yml` 后执行：

```powershell
git add README.md AGENTS.md docs skills tests/test_docs.py
git commit -m "docs: add progressive offline evaluation guides"
```

### Task 9: 真实依赖包、冒烟推理和最终质量门禁

**Files:**
- Modify: `scripts/dependencies.json`
- Modify: `third_party/README.md`
- Create: `CHANGELOG.md`

- [ ] **Step 1: 下载官方依赖并记录实测哈希**

执行准备脚本的下载阶段，将每个下载文件的 `Get-FileHash -Algorithm SHA256` 与官方发布信息核对，再把实际值固化到 `scripts/dependencies.json`。不使用 `latest` URL。

Run: `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/prepare_offline.ps1 -CacheDir D:\proj\llm1b_meeting_eval-cache -OutputDir dist`  
Expected: 生成版本化 ZIP 和 `.sha256`，脚本退出 0。

- [ ] **Step 2: 验证完整离线包**

Run: `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/verify_bundle.ps1 -BundleRoot dist\llm1b_meeting_eval-offline -SmokeTest`  
Expected: 所有结构、哈希和 `meeting_eval validate` 检查通过。

- [ ] **Step 3: 使用真实模型做受控冒烟推理**

在 Git 忽略的临时 `data` 中建立四组目录，只放一个开发用十句会议对话 TXT；运行 `run.bat`，确认模型原始输出包含且解析出：

```text
总结：...
开会？：是/否/无法判断
置信度：...%
```

该夹具和结果不提交、不作为正式评测数据。确认服务仅监听 `127.0.0.1` 且退出后无残留 `llama-server` 进程。

- [ ] **Step 4: 执行最终自动化门禁**

Run: `$env:PYTHONPATH='src'; python -m unittest discover -s tests -v`  
Expected: 全部测试 `OK`。  
Run: `git diff --check`  
Expected: 无输出。  
Run: `git status --short`  
Expected: 只显示本任务有意修改的文件；`data/runtime/models/results/dist` 均不出现。

- [ ] **Step 5: 文档与规格自检**

Run: `$patterns = @('TB' + 'D', 'TO' + 'DO', '待' + '定', '准确率'); rg -n ($patterns -join '|') README.md AGENTS.md docs skills src scripts`  
Expected: 无占位符；“准确率”只出现在明确禁止误称或解释限制的语境。检查 README 的所有命令可从仓库根目录直接复制执行。

- [ ] **Step 6: 写变更记录并提交**

`CHANGELOG.md` 记录首版的离线推理、四条件报告、断点续跑、离线 ZIP 和 AI Skill。检查 `.agent/config.yml` 后执行：

```powershell
git add scripts/dependencies.json third_party/README.md CHANGELOG.md
git commit -m "chore: finalize reproducible offline release"
```

- [ ] **Step 7: 推送 GitHub**

Run: `git push -u origin main`  
Expected: 远程 `main` 更新成功。离线 ZIP 因体积不进入 Git；若本机 GitHub CLI 已认证，则单独创建 release 并上传 ZIP 与 `.sha256`，否则在最终交付中给出本地文件绝对路径和手动发布命令。

## 实施计划自检

- 规格覆盖：目标、非目标、数据扫描、提示词、解析、模型进程、增量持久化、报告、离线包、渐进文档、Skill、隐私、限制和验证均对应 Task 1-9。
- 占位符检查：计划不包含未定义的实现占位。
- 类型一致性：`AppConfig`、`Sample`、`ParsedResponse`、`PredictionRecord`、`DiscoveryIssue` 和 `RunResult` 的生产者与消费者命名一致。
- 范围检查：没有训练、音频处理、负样本、Web UI、云服务或数据库任务。
- 提交策略：每个任务均要求先检查 `.agent/config.yml`；当前仓库缺少该文件，因此使用默认自动提交。
