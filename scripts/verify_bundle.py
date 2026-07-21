from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
from pathlib import Path


class BundleVerificationError(RuntimeError):
    pass


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        while chunk := source.read(4 * 1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def verify_bundle(bundle_root: Path, smoke_test: bool = False) -> None:
    root = bundle_root.expanduser().resolve()
    if not root.is_dir():
        raise BundleVerificationError(f"离线包目录不存在：{root}")
    manifest_path = root / "bundle-manifest.json"
    if not manifest_path.is_file():
        raise BundleVerificationError(f"缺少离线包清单：{manifest_path}")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise BundleVerificationError(f"无法读取离线包清单：{exc}") from exc
    if manifest.get("schema_version") != 1:
        raise BundleVerificationError(
            f"不支持的离线包清单版本：{manifest.get('schema_version')}"
        )

    for item in manifest.get("critical_files", []):
        relative = Path(item["path"])
        path = root / relative
        if not path.is_file():
            raise BundleVerificationError(f"离线包缺少必需文件：{relative.as_posix()}")
        actual = sha256_file(path)
        expected = str(item["sha256"]).casefold()
        if actual != expected:
            raise BundleVerificationError(
                f"SHA-256 校验失败：{relative.as_posix()}；期望 {expected}，实际 {actual}"
            )

    for condition in manifest.get("conditions", []):
        if not (root / "data" / condition).is_dir():
            raise BundleVerificationError(f"缺少数据目录：data/{condition}")

    if smoke_test:
        python_exe = root / "runtime" / "python" / "python.exe"
        completed = subprocess.run(
            [str(python_exe), "-c", "import meeting_eval; print(meeting_eval.__version__)"],
            cwd=root,
            check=False,
        )
        if completed.returncode:
            raise BundleVerificationError(
                f"便携 Python 无法导入 meeting_eval，退出码：{completed.returncode}"
            )
        llama_exe = root / "runtime" / "llama" / "llama-server.exe"
        completed = subprocess.run(
            [str(llama_exe), "--version"],
            cwd=root,
            stdout=subprocess.DEVNULL,
            check=False,
        )
        if completed.returncode:
            raise BundleVerificationError(
                f"llama-server --version 失败，退出码：{completed.returncode}"
            )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="校验会议评测离线包")
    parser.add_argument("--bundle-root", type=Path, required=True)
    parser.add_argument("--smoke-test", action="store_true")
    args = parser.parse_args(argv)
    try:
        verify_bundle(args.bundle_root, args.smoke_test)
    except BundleVerificationError as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 1
    print(f"离线包校验通过：{args.bundle_root.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
