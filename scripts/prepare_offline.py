from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from verify_bundle import sha256_file, verify_bundle


class PreparationError(RuntimeError):
    pass


def _safe_child(parent: Path, child: Path) -> Path:
    parent = parent.expanduser().resolve()
    child = child.expanduser().resolve()
    if child == parent or parent not in child.parents:
        raise PreparationError(f"拒绝修改输出目录之外的路径：{child}")
    return child


def _download_with_resume(url: str, partial: Path, retries: int = 5) -> None:
    last_error: BaseException | None = None
    for attempt in range(retries):
        start = partial.stat().st_size if partial.exists() else 0
        headers = {"User-Agent": "llm1b-meeting-eval/0.1"}
        if start:
            headers["Range"] = f"bytes={start}-"
        request = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=120) as response:
                append = start > 0 and getattr(response, "status", 200) == 206
                with partial.open("ab" if append else "wb") as output:
                    shutil.copyfileobj(response, output, length=4 * 1024 * 1024)
            return
        except (OSError, urllib.error.URLError) as exc:
            last_error = exc
            if attempt + 1 < retries:
                time.sleep(min(2**attempt, 8))
    raise PreparationError(f"下载失败：{url}；{last_error}")


def _cached_dependency(
    dependency: dict[str, Any], cache_dir: Path, skip_download: bool
) -> Path:
    destination = cache_dir / dependency["file_name"]
    expected = str(dependency["sha256"]).casefold()
    expected_size = int(dependency["size"])
    if (
        destination.is_file()
        and destination.stat().st_size == expected_size
        and sha256_file(destination) == expected
    ):
        print(f"使用缓存：{destination.name}")
        return destination
    if dependency.get("kind") == "generated":
        raise PreparationError(
            f"生成模型缺失或校验失败：{destination}\n"
            f"请先运行：python scripts\\build_qwen35_2b_model.py "
            f"--cache-dir \"{cache_dir}\""
        )
    if skip_download:
        raise PreparationError(f"缓存文件缺失或 SHA-256 不匹配：{destination}")
    cache_dir.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        _safe_child(cache_dir, destination).unlink()
    partial = destination.with_name(destination.name + ".part")
    print(f"下载：{dependency['name']}")
    _download_with_resume(str(dependency["url"]), partial)
    partial.replace(destination)
    actual = sha256_file(destination)
    actual_size = destination.stat().st_size
    if actual_size != expected_size or actual != expected:
        raise PreparationError(
            f"下载文件校验失败：{destination}；"
            f"期望 {expected_size} 字节/{expected}，"
            f"实际 {actual_size} 字节/{actual}"
        )
    return destination


def _extract_zip(archive_path: Path, destination: Path) -> None:
    destination.mkdir(parents=True, exist_ok=True)
    root = destination.resolve()
    with zipfile.ZipFile(archive_path) as archive:
        for member in archive.infolist():
            target = (destination / member.filename).resolve()
            if target != root and root not in target.parents:
                raise PreparationError(f"压缩包包含不安全路径：{member.filename}")
        archive.extractall(destination)


def _copy_project_item(project_root: Path, bundle_root: Path, relative: str) -> None:
    source = project_root / relative
    if not source.exists():
        return
    destination = bundle_root / relative
    destination.parent.mkdir(parents=True, exist_ok=True)
    if source.is_dir():
        shutil.copytree(source, destination, dirs_exist_ok=True)
    else:
        shutil.copy2(source, destination)


def _dependency(manifest: dict[str, Any], identifier: str) -> dict[str, Any]:
    matches = [item for item in manifest["dependencies"] if item.get("id") == identifier]
    if len(matches) != 1:
        raise PreparationError(f"依赖清单必须且只能包含一个 '{identifier}' 条目")
    return matches[0]


def _git_commit(project_root: Path) -> str | None:
    completed = subprocess.run(
        ["git", "-C", str(project_root), "rev-parse", "HEAD"],
        capture_output=True,
        text=True,
        check=False,
    )
    return completed.stdout.strip() if completed.returncode == 0 else None


def _write_archive(bundle_root: Path, archive_path: Path) -> None:
    with zipfile.ZipFile(archive_path, "w", allowZip64=True) as archive:
        for path in sorted(bundle_root.rglob("*")):
            arcname = path.relative_to(bundle_root.parent).as_posix()
            if path.is_dir():
                archive.write(path, arcname.rstrip("/") + "/", zipfile.ZIP_STORED)
                continue
            compression = (
                zipfile.ZIP_STORED
                if path.suffix.casefold() == ".gguf"
                else zipfile.ZIP_DEFLATED
            )
            archive.write(path, arcname, compress_type=compression)


def prepare(
    project_root: Path,
    dependencies_path: Path,
    cache_dir: Path,
    output_dir: Path,
    skip_download: bool,
    no_archive: bool,
) -> Path:
    try:
        dependencies = json.loads(dependencies_path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise PreparationError(f"无法读取依赖清单：{exc}") from exc
    if dependencies.get("schema_version") != 2:
        raise PreparationError(
            f"不支持的依赖清单版本：{dependencies.get('schema_version')}"
        )

    python_dependency = _dependency(dependencies, "python")
    llama_dependency = _dependency(dependencies, "llama")
    model_dependency = _dependency(dependencies, "model")
    llama_license_dependency = _dependency(dependencies, "llama_license")
    model_license_dependency = _dependency(dependencies, "model_license")
    cache_dir.mkdir(parents=True, exist_ok=True)
    output_dir.mkdir(parents=True, exist_ok=True)
    python_archive = _cached_dependency(python_dependency, cache_dir, skip_download)
    llama_archive = _cached_dependency(llama_dependency, cache_dir, skip_download)
    model_file = _cached_dependency(model_dependency, cache_dir, skip_download)
    llama_license_file = _cached_dependency(
        llama_license_dependency, cache_dir, skip_download
    )
    model_license_file = _cached_dependency(
        model_license_dependency, cache_dir, skip_download
    )

    bundle_root = _safe_child(output_dir, output_dir / dependencies["bundle_name"])
    if bundle_root.exists():
        shutil.rmtree(bundle_root)
    bundle_root.mkdir(parents=True)
    for relative in (
        "src",
        "tests",
        "prompts",
        "skills",
        "docs",
        "third_party",
        "README.md",
        "AGENTS.md",
        "LICENSE",
        "CHANGELOG.md",
        "pyproject.toml",
        "config.example.json",
        "run.bat",
        "scripts/run.py",
        "scripts/test.py",
        "scripts/build_qwen35_2b_model.py",
        "scripts/model-build-requirements.txt",
        "scripts/verify_bundle.py",
        "scripts/dependencies.json",
    ):
        _copy_project_item(project_root, bundle_root, relative)

    python_root = bundle_root / "runtime" / "python"
    llama_root = bundle_root / "runtime" / "llama"
    models_root = bundle_root / "models"
    _extract_zip(python_archive, python_root)
    _extract_zip(llama_archive, llama_root)
    models_root.mkdir(parents=True, exist_ok=True)

    llama_servers = list(llama_root.rglob("llama-server.exe"))
    if not llama_servers:
        raise PreparationError("llama.cpp 压缩包中没有 llama-server.exe")
    expected_llama = llama_root / "llama-server.exe"
    if llama_servers[0] != expected_llama:
        for sibling in llama_servers[0].parent.iterdir():
            target = llama_root / sibling.name
            if sibling.is_dir():
                shutil.copytree(sibling, target, dirs_exist_ok=True)
            else:
                shutil.copy2(sibling, target)

    pth_files = list(python_root.glob("python*._pth"))
    if not pth_files:
        raise PreparationError("Python embeddable 压缩包中没有 python*._pth")
    pth_lines = pth_files[0].read_text(encoding="ascii").splitlines()
    if r"..\..\src" not in pth_lines:
        pth_lines.append(r"..\..\src")
    pth_files[0].write_text("\n".join(pth_lines) + "\n", encoding="ascii")

    installed_model = models_root / model_dependency["file_name"]
    shutil.copy2(model_file, installed_model)
    licenses_root = bundle_root / "third_party" / "licenses"
    licenses_root.mkdir(parents=True, exist_ok=True)
    shutil.copy2(llama_license_file, licenses_root / "llama.cpp-LICENSE.txt")
    shutil.copy2(model_license_file, licenses_root / "Qwen3.5-LICENSE.txt")
    config_template = json.loads(
        (project_root / "config.example.json").read_text(encoding="utf-8")
    )
    conditions = list(config_template["conditions"])
    for condition in conditions:
        (bundle_root / "data" / condition).mkdir(parents=True, exist_ok=True)

    critical_paths = [
        Path("run.bat"),
        Path("config.example.json"),
        Path("prompts/meeting_scene_v1.txt"),
        Path("src/meeting_eval/cli.py"),
        Path("runtime/python/python.exe"),
        Path("runtime/llama/llama-server.exe"),
        Path("models") / model_dependency["file_name"],
        Path("third_party/licenses/llama.cpp-LICENSE.txt"),
        Path("third_party/licenses/Qwen3.5-LICENSE.txt"),
    ]
    critical_files = []
    for relative in critical_paths:
        path = bundle_root / relative
        if not path.is_file():
            raise PreparationError(f"组装后缺少必需文件：{relative.as_posix()}")
        critical_files.append(
            {"path": relative.as_posix(), "sha256": sha256_file(path)}
        )

    bundle_manifest = {
        "schema_version": 1,
        "bundle_name": dependencies["bundle_name"],
        "bundle_version": dependencies["bundle_version"],
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "git_commit": _git_commit(project_root),
        "conditions": conditions,
        "model_relative_path": f"models/{model_dependency['file_name']}",
        "dependencies": dependencies["dependencies"],
        "critical_files": critical_files,
    }
    (bundle_root / "bundle-manifest.json").write_text(
        json.dumps(bundle_manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    verify_bundle(bundle_root)

    if not no_archive:
        archive_name = f"{dependencies['bundle_name']}-{dependencies['bundle_version']}.zip"
        archive_path = _safe_child(output_dir, output_dir / archive_name)
        if archive_path.exists():
            archive_path.unlink()
        _write_archive(bundle_root, archive_path)
        archive_hash = sha256_file(archive_path)
        archive_path.with_suffix(archive_path.suffix + ".sha256").write_text(
            f"{archive_hash}  {archive_name}\n", encoding="ascii"
        )
        print(f"离线 ZIP：{archive_path}")
        print(f"ZIP SHA-256：{archive_hash}")
    print(f"离线目录：{bundle_root}")
    return bundle_root


def main(argv: list[str] | None = None) -> int:
    script_path = Path(__file__).resolve()
    project_root = script_path.parents[1]
    parser = argparse.ArgumentParser(description="制作 Windows CPU 离线推理包")
    parser.add_argument(
        "--dependencies",
        type=Path,
        default=script_path.parent / "dependencies.json",
    )
    parser.add_argument(
        "--cache-dir",
        type=Path,
        default=project_root.parent / f"{project_root.name}-cache",
    )
    parser.add_argument("--output-dir", type=Path, default=project_root / "dist")
    parser.add_argument("--skip-download", action="store_true")
    parser.add_argument("--no-archive", action="store_true")
    args = parser.parse_args(argv)
    try:
        prepare(
            project_root,
            args.dependencies.expanduser().resolve(),
            args.cache_dir.expanduser().resolve(),
            args.output_dir.expanduser().resolve(),
            args.skip_download,
            args.no_archive,
        )
    except (PreparationError, OSError, zipfile.BadZipFile) as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
