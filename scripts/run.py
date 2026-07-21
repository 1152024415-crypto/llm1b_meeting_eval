from __future__ import annotations

import shutil
import sys
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    project_root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(project_root / "src"))

    config_path = project_root / "config.json"
    example_path = project_root / "config.example.json"
    if not config_path.is_file():
        if not example_path.is_file():
            print(f"错误：缺少配置模板：{example_path}", file=sys.stderr)
            return 2
        shutil.copy2(example_path, config_path)
        print(f"已创建配置文件：{config_path}")

    from meeting_eval.cli import main as cli_main

    arguments = argv if argv is not None else sys.argv[1:]
    return cli_main(["--config", str(config_path), "run", *arguments])


if __name__ == "__main__":
    raise SystemExit(main())

