from __future__ import annotations

import argparse
import json
import os
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import venv
from pathlib import Path

from loaf_reader.config import DEFAULT_CONFIG, ensure_data_dirs, get_data_dir
from loaf_reader.storage import read_json, write_json


def main() -> int:
    parser = argparse.ArgumentParser(description="Start Codex Loaf Reader service")
    parser.add_argument("action", nargs="?", choices=["run", "start", "status", "stop"], default="run")
    parser.add_argument("--host", default=DEFAULT_CONFIG["host"])
    parser.add_argument("--port", type=int, default=int(DEFAULT_CONFIG["preferredPort"]))
    parser.add_argument("--data-dir", default=None)
    args = parser.parse_args()

    data_dir = Path(args.data_dir).expanduser() if args.data_dir else get_data_dir()
    session_path = data_dir / "session.json"
    if args.action == "status":
        return _print_status(session_path)
    if args.action == "stop":
        return _stop_service(session_path)
    try:
        ensure_data_dirs(data_dir)
        return _start_service(args.host, args.port, data_dir, session_path)
    except PermissionError as exc:
        print(f"Cannot start reader: {exc}. Check local permissions for {args.host} and {data_dir}.", file=sys.stderr)
        return 1


def _start_service(host: str, preferred_port: int, data_dir: Path, session_path: Path) -> int:
    existing = read_json(session_path, {})
    existing_url = existing.get("url")
    if existing_url and _status_ok(existing_url):
        print(existing_url)
        return 0

    port = _find_port(host, preferred_port)
    url = f"http://{host}:{port}/"
    server_script = Path(__file__).resolve().parent / "server.py"
    server_python = _resolve_server_python(data_dir)
    command = [server_python, str(server_script), "--host", host, "--port", str(port), "--data-dir", str(data_dir)]
    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    # Codex captures the launcher's output. Inheriting its pipes keeps the
    # command open until the server exits and mixes Flask logs into the URL.
    process = subprocess.Popen(
        command,
        cwd=server_script.parents[1],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=os.name != "nt",
        creationflags=creationflags,
    )
    for _ in range(40):
        if _status_ok(url):
            write_json(session_path, {"url": url, "pid": process.pid, "port": port, "startedAt": int(time.time())})
            print(url)
            return 0
        if process.poll() is not None:
            break
        time.sleep(0.25)
    if process.poll() is None:
        process.terminate()
        process.wait(timeout=5)
    print(f"Failed to start Codex Loaf Reader at {url}", file=sys.stderr)
    return 1


def _resolve_server_python(data_dir: Path) -> str:
    current_python = Path(sys.executable)
    if _python_has_module(current_python, "flask"):
        return str(current_python)

    venv_dir = data_dir / "runtime" / "venv"
    venv_python = _venv_python(venv_dir)
    if not venv_python.exists():
        venv_dir.parent.mkdir(parents=True, exist_ok=True)
        venv.EnvBuilder(with_pip=True, clear=False).create(venv_dir)

    if not _python_has_module(venv_python, "flask"):
        requirements = Path(__file__).resolve().parents[1] / "requirements.txt"
        env = os.environ.copy()
        env["PIP_DISABLE_PIP_VERSION_CHECK"] = "1"
        subprocess.check_call(
            [str(venv_python), "-m", "pip", "install", "--disable-pip-version-check", "-r", str(requirements)],
            cwd=str(Path(__file__).resolve().parents[1]),
            env=env,
            stdout=subprocess.DEVNULL,
        )
    return str(venv_python)


def _venv_python(venv_dir: Path) -> Path:
    if os.name == "nt":
        return venv_dir / "Scripts" / "python.exe"
    return venv_dir / "bin" / "python"


def _python_has_module(python_path: Path, module_name: str) -> bool:
    result = subprocess.run(
        [str(python_path), "-c", f"import {module_name}"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    return result.returncode == 0


def _print_status(session_path: Path) -> int:
    session = read_json(session_path, {})
    url = session.get("url")
    running = bool(url and _status_ok(url))
    payload = {
        "state": "running" if running else "stopped",
        "url": url,
        "pid": session.get("pid"),
        "port": session.get("port"),
    }
    print(json.dumps(payload, ensure_ascii=False))
    return 0


def _stop_service(session_path: Path) -> int:
    session = read_json(session_path, {})
    url = session.get("url")
    pid = session.get("pid")
    if pid:
        try:
            os.kill(int(pid), signal.SIGTERM)
        except OSError:
            pass
    if url:
        for _ in range(30):
            if not _status_ok(url):
                break
            time.sleep(0.1)
    session_path.unlink(missing_ok=True)
    print(json.dumps({"state": "stopped", "url": url, "pid": pid}, ensure_ascii=False))
    return 0


def _status_ok(url: str) -> bool:
    try:
        with urllib.request.urlopen(url + "api/status", timeout=0.5) as response:
            if response.status != 200:
                return False
            payload = json.loads(response.read().decode("utf-8"))
            return payload.get("status") == "ok"
    except (OSError, urllib.error.URLError, json.JSONDecodeError):
        return False


def _find_port(host: str, preferred: int) -> int:
    for port in range(preferred, preferred + 50):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind((host, port))
                return port
            except PermissionError:
                raise
            except OSError:
                continue
    raise RuntimeError("No available local port")


if __name__ == "__main__":
    raise SystemExit(main())
