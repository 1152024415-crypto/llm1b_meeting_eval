from __future__ import annotations

import sys
import unittest
import warnings
from pathlib import Path


def main() -> int:
    project_root = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(project_root))
    sys.path.insert(0, str(project_root / "src"))
    warnings.simplefilter("error", ResourceWarning)
    suite = unittest.defaultTestLoader.discover(str(project_root / "tests"))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
