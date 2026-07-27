from __future__ import annotations

import argparse
import os
import signal
from pathlib import Path

from loaf_reader.app import create_app
from loaf_reader.config import DEFAULT_CONFIG, get_data_dir


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Codex Loaf Reader service")
    parser.add_argument("--host", default=DEFAULT_CONFIG["host"])
    parser.add_argument("--port", type=int, default=DEFAULT_CONFIG["preferredPort"])
    parser.add_argument("--data-dir", default=None)
    args = parser.parse_args()

    data_dir = Path(args.data_dir).expanduser() if args.data_dir else get_data_dir()
    app = create_app(data_dir, shutdown_callback=_shutdown_process)
    app.run(host=args.host, port=args.port)


def _shutdown_process() -> None:
    os.kill(os.getpid(), signal.SIGTERM)


if __name__ == "__main__":
    main()
