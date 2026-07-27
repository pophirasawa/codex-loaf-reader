from __future__ import annotations

import importlib.util
from pathlib import Path
import sys


def main() -> int:
    scripts_dir = Path(__file__).resolve().parent / "scripts"
    if str(scripts_dir) not in sys.path:
        sys.path.insert(0, str(scripts_dir))
    launcher_path = scripts_dir / "start-reader.py"
    spec = importlib.util.spec_from_file_location("codex_loaf_reader_launcher", launcher_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Unable to load launcher: {launcher_path}")
    launcher = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(launcher)
    return launcher.main()


if __name__ == "__main__":
    raise SystemExit(main())
