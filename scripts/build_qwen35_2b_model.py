from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from pathlib import Path
from typing import Any


class ModelBuildError(RuntimeError):
    pass


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        while chunk := source.read(16 * 1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def conversion_command(
    python: Path, converter: Path, source: Path, output: Path
) -> list[str]:
    return [
        str(python),
        str(converter),
        str(source),
        "--outfile",
        str(output),
        "--outtype",
        "f16",
        "--no-mtp",
    ]


def quantize_command(executable: Path, source: Path, output: Path) -> list[str]:
    return [str(executable), str(source), str(output), "Q4_K_M"]


def _dependency(manifest: dict[str, Any], identifier: str) -> dict[str, Any]:
    matches = [item for item in manifest["dependencies"] if item.get("id") == identifier]
    if len(matches) != 1:
        raise ModelBuildError(f"依赖清单必须且只能包含一个 '{identifier}' 条目")
    return matches[0]


def _verified(path: Path, expected_size: int, expected_sha256: str) -> bool:
    return (
        path.is_file()
        and path.stat().st_size == expected_size
        and sha256_file(path) == expected_sha256.casefold()
    )


def _download_with_resume(url: str, destination: Path, retries: int = 10) -> None:
    partial = destination.with_name(destination.name + ".part")
    destination.parent.mkdir(parents=True, exist_ok=True)
    last_error: BaseException | None = None
    for attempt in range(retries):
        start = partial.stat().st_size if partial.exists() else 0
        headers = {"User-Agent": "llm1b-meeting-eval-model-builder/0.3"}
        if start:
            headers["Range"] = f"bytes={start}-"
        request = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=180) as response:
                append = start > 0 and getattr(response, "status", 200) == 206
                with partial.open("ab" if append else "wb") as output:
                    shutil.copyfileobj(response, output, length=16 * 1024 * 1024)
            partial.replace(destination)
            return
        except (OSError, urllib.error.URLError) as exc:
            last_error = exc
            if attempt + 1 < retries:
                time.sleep(min(2**attempt, 16))
    raise ModelBuildError(f"下载失败：{url}；{last_error}")


def _ensure_download(
    name: str,
    url: str,
    destination: Path,
    expected_size: int,
    expected_sha256: str,
    skip_download: bool,
) -> Path:
    if _verified(destination, expected_size, expected_sha256):
        print(f"使用已校验缓存：{destination.name}")
        return destination
    if skip_download:
        raise ModelBuildError(f"缓存缺失或校验失败：{destination}")
    if destination.exists():
        destination.unlink()
    print(f"下载：{name}")
    _download_with_resume(url, destination)
    if not _verified(destination, expected_size, expected_sha256):
        actual_size = destination.stat().st_size if destination.exists() else -1
        actual_hash = sha256_file(destination) if destination.is_file() else "missing"
        raise ModelBuildError(
            f"下载校验失败：{destination}；期望 {expected_size} 字节/"
            f"{expected_sha256}，实际 {actual_size} 字节/{actual_hash}"
        )
    return destination


def _ensure_model_source(
    model: dict[str, Any], cache_dir: Path, skip_download: bool
) -> Path:
    revision = str(model["source_revision"])
    repository = str(model["source_repository"])
    source_dir = cache_dir / f"Qwen3.5-2B-official-{revision[:8]}"
    source_dir.mkdir(parents=True, exist_ok=True)
    base_url = f"https://huggingface.co/{repository}/resolve/{revision}"
    for item in model["source_files"]:
        file_name = str(item["file_name"])
        quoted_name = urllib.parse.quote(file_name, safe="/")
        _ensure_download(
            f"{repository}@{revision[:8]}/{file_name}",
            f"{base_url}/{quoted_name}?download=true",
            source_dir / file_name,
            int(item["size"]),
            str(item["sha256"]),
            skip_download,
        )
    return source_dir


def _run(command: list[str], cwd: Path | None = None) -> None:
    print("执行：" + subprocess.list2cmdline(command))
    completed = subprocess.run(command, cwd=cwd, check=False)
    if completed.returncode:
        raise ModelBuildError(
            f"命令失败，退出码 {completed.returncode}：{subprocess.list2cmdline(command)}"
        )


def _ensure_llama_source(
    cache_dir: Path, llama: dict[str, Any], skip_download: bool
) -> Path:
    source_dir = cache_dir / f"llama.cpp-{llama['version']}-src"
    converter = source_dir / "convert_hf_to_gguf.py"
    expected_commit = str(llama["commit"])
    if converter.is_file():
        completed = subprocess.run(
            ["git", "-C", str(source_dir), "rev-parse", "HEAD"],
            capture_output=True,
            text=True,
            check=False,
        )
        if completed.returncode == 0 and completed.stdout.strip() == expected_commit:
            return source_dir
        raise ModelBuildError(f"llama.cpp 源码目录提交不匹配：{source_dir}")
    if skip_download:
        raise ModelBuildError(f"缺少 llama.cpp 源码：{source_dir}")
    if source_dir.exists() and any(source_dir.iterdir()):
        raise ModelBuildError(f"拒绝覆盖非空源码目录：{source_dir}")
    _run(
        [
            "git",
            "clone",
            "--branch",
            str(llama["version"]),
            "--depth",
            "1",
            "https://github.com/ggml-org/llama.cpp.git",
            str(source_dir),
        ]
    )
    completed = subprocess.run(
        ["git", "-C", str(source_dir), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=False,
    )
    if completed.returncode or completed.stdout.strip() != expected_commit:
        raise ModelBuildError("llama.cpp b9637 提交校验失败")
    return source_dir


def _safe_extract_zip(archive_path: Path, destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    root = destination.resolve()
    with zipfile.ZipFile(archive_path) as archive:
        for member in archive.infolist():
            target = (destination / member.filename).resolve()
            if target != root and root not in target.parents:
                raise ModelBuildError(f"压缩包包含不安全路径：{member.filename}")
        archive.extractall(destination)


def _ensure_quantizer(
    cache_dir: Path, llama: dict[str, Any], skip_download: bool
) -> Path:
    archive = _ensure_download(
        str(llama["name"]),
        str(llama["url"]),
        cache_dir / str(llama["file_name"]),
        int(llama["size"]),
        str(llama["sha256"]),
        skip_download,
    )
    binary_dir = cache_dir / f"llama-{llama['version']}-bin"
    quantizer = binary_dir / "llama-quantize.exe"
    if not quantizer.is_file():
        _safe_extract_zip(archive, binary_dir)
    if not quantizer.is_file():
        raise ModelBuildError(f"llama.cpp 压缩包缺少 llama-quantize.exe：{archive}")
    return quantizer


def _python_has_converter_dependencies(python: Path) -> bool:
    completed = subprocess.run(
        [
            str(python),
            "-c",
            "import numpy, safetensors, sentencepiece, torch, transformers",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    return completed.returncode == 0


def _ensure_builder_python(cache_dir: Path, requested: Path | None) -> Path:
    if requested is not None:
        python = requested.expanduser().resolve()
        if not python.is_file() or not _python_has_converter_dependencies(python):
            raise ModelBuildError(f"指定的构建 Python 缺少转换依赖：{python}")
        return python
    venv_dir = cache_dir / "model-builder-venv"
    python = venv_dir / "Scripts" / "python.exe"
    if python.is_file() and _python_has_converter_dependencies(python):
        return python
    if venv_dir.exists():
        raise ModelBuildError(
            f"构建环境不完整：{venv_dir}；可删除该专用目录后重试，"
            "或用 --builder-python 指向已安装依赖的 Python"
        )
    _run([sys.executable, "-m", "venv", str(venv_dir)])
    requirements = Path(__file__).with_name("model-build-requirements.txt")
    _run([str(python), "-m", "pip", "install", "-r", str(requirements)])
    if not _python_has_converter_dependencies(python):
        raise ModelBuildError(f"构建 Python 依赖安装后仍无法导入：{python}")
    return python


def _write_receipt(cache_dir: Path, final_path: Path, model: dict[str, Any]) -> None:
    receipt = {
        "schema_version": 1,
        "model": model["name"],
        "output": str(final_path),
        "size": final_path.stat().st_size,
        "sha256": sha256_file(final_path),
        "source_repository": model["source_repository"],
        "source_revision": model["source_revision"],
        "llama_version": model["builder_version"],
        "llama_commit": model["builder_commit"],
        "conversion_outtype": "f16",
        "exclude_mtp": True,
        "quantization": "Q4_K_M",
    }
    receipt_path = cache_dir / "Qwen3.5-2B-build-receipt.json"
    receipt_path.write_text(
        json.dumps(receipt, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def build_model(
    manifest_path: Path,
    cache_dir: Path,
    builder_python: Path | None,
    skip_download: bool,
    force: bool,
) -> Path:
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise ModelBuildError(f"无法读取依赖清单：{exc}") from exc
    if manifest.get("schema_version") != 2:
        raise ModelBuildError("模型构建器仅支持 schema_version=2")
    model = _dependency(manifest, "model")
    llama = _dependency(manifest, "llama")
    if model.get("kind") != "generated":
        raise ModelBuildError("模型清单必须声明 kind=generated")
    cache_dir.mkdir(parents=True, exist_ok=True)
    final_path = cache_dir / str(model["file_name"])
    expected_size = int(model["size"])
    expected_hash = str(model["sha256"])
    if not force and _verified(final_path, expected_size, expected_hash):
        _write_receipt(cache_dir, final_path, model)
        print(f"模型已存在且校验通过：{final_path}")
        return final_path

    source_dir = _ensure_model_source(model, cache_dir, skip_download)
    llama_source = _ensure_llama_source(cache_dir, llama, skip_download)
    quantizer = _ensure_quantizer(cache_dir, llama, skip_download)
    python = _ensure_builder_python(cache_dir, builder_python)
    f16_path = cache_dir / "Qwen3.5-2B-F16.gguf"
    candidate = final_path.with_name(final_path.name + ".building")
    for generated in (f16_path, candidate):
        if generated.exists():
            generated.unlink()

    _run(
        conversion_command(
            python,
            llama_source / "convert_hf_to_gguf.py",
            source_dir,
            f16_path,
        ),
        cwd=llama_source,
    )
    _run(
        quantize_command(quantizer, f16_path, candidate),
        cwd=quantizer.parent,
    )
    if not _verified(candidate, expected_size, expected_hash):
        actual_size = candidate.stat().st_size if candidate.exists() else -1
        actual_hash = sha256_file(candidate) if candidate.is_file() else "missing"
        raise ModelBuildError(
            "生成 GGUF 与发布契约不一致；"
            f"期望 {expected_size} 字节/{expected_hash}，"
            f"实际 {actual_size} 字节/{actual_hash}"
        )
    candidate.replace(final_path)
    license_source = source_dir / "LICENSE"
    license_target = cache_dir / "Qwen3.5-LICENSE.txt"
    shutil.copy2(license_source, license_target)
    _write_receipt(cache_dir, final_path, model)
    print(f"模型构建完成：{final_path}")
    print(f"SHA-256：{sha256_file(final_path)}")
    return final_path


def main(argv: list[str] | None = None) -> int:
    script_path = Path(__file__).resolve()
    project_root = script_path.parents[1]
    parser = argparse.ArgumentParser(
        description="从固定官方权重构建 Qwen3.5-2B Q4_K_M GGUF"
    )
    parser.add_argument(
        "--manifest", type=Path, default=script_path.with_name("dependencies.json")
    )
    parser.add_argument(
        "--cache-dir",
        type=Path,
        default=project_root.parent / f"{project_root.name}-cache",
    )
    parser.add_argument("--builder-python", type=Path)
    parser.add_argument("--skip-download", action="store_true")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args(argv)
    try:
        build_model(
            args.manifest.expanduser().resolve(),
            args.cache_dir.expanduser().resolve(),
            args.builder_python,
            args.skip_download,
            args.force,
        )
    except (ModelBuildError, OSError, zipfile.BadZipFile) as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
